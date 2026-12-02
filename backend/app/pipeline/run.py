"""The analysis job executed by the RQ worker (FR5.6-FR5.9, REL-3/4/7/8).

    run_analysis(analysis_id)   entry point enqueued by the API

Per image: original from MinIO -> preprocess (resize, colour correction) -> segment ->
mask + overlay + class coverage -> files back to MinIO. Database rows are updated only at the end,
in one transaction, so a result is saved completely or not at all (REL-4).
Paired mode currently segments both images; alignment + change detection come in Phase 4.
"""

import io
import logging
import time

import numpy as np
from flask import current_app, has_app_context
from PIL import Image as PILImage
from PIL import ImageOps
from reefpulse_ml.classes import CLASS_COLORS, CLASS_KEYS, NUM_CLASSES
from reefpulse_ml.preprocessing import color_correct, resize_long_side
from rq.timeouts import JobTimeoutException

from .. import arhs, storage
from ..extensions import db
from ..models import Analysis, AnalysisMode, ArhsRecord, HealthCategory, JobStatus, utcnow
from .segmenter import get_segmenter

log = logging.getLogger(__name__)

FAILED_GENERIC = "The analysis could not be completed. Please try again."
FAILED_TIMEOUT = "The analysis took longer than 5 minutes and was stopped. Please try again."
FAILED_IMAGE = "The image could not be read. Please upload a different JPEG or PNG file."

COLOR_LUT = np.array(CLASS_COLORS, dtype=np.uint8)


_worker_app = None


def run_analysis(analysis_id: str) -> None:
    if has_app_context():  # called inside an app (tests)
        _run(analysis_id)
        return
    global _worker_app
    if _worker_app is None:  # one app per worker process, a fresh app context per job
        from .. import create_app

        _worker_app = create_app()
    with _worker_app.app_context():  # teardown removes the DB session after each job
        _run(analysis_id)


def _run(analysis_id: str) -> None:
    analysis = db.session.get(Analysis, _uuid(analysis_id))
    if analysis is None or analysis.status not in (JobStatus.QUEUED, JobStatus.PROCESSING):
        log.warning("analysis %s not found or not runnable", analysis_id)
        return
    analysis.status, analysis.started_at = JobStatus.PROCESSING, utcnow()
    db.session.commit()

    t0 = time.perf_counter()
    try:
        segmenter = get_segmenter()
        results = [(image, process_image(analysis, image, segmenter)) for image in analysis.images]
        score = None
        if analysis.mode == AnalysisMode.SINGLE:  # pairs get the 4-weight ARHS in Phase 4
            score = arhs.score_single(results[0][1]["coverage"])
    except Exception as exc:  # noqa: BLE001 - every failure must end as a Failed job
        db.session.rollback()
        _fail(analysis, exc)
        return

    for image, fields in results:  # REL-4: everything in one commit
        for k, v in fields.items():
            setattr(image, k, v)
    if score is not None:
        image = results[0][0]
        db.session.add(
            ArhsRecord(
                analysis_id=analysis.id,
                user_id=analysis.user_id,
                location_id=analysis.location_id,
                score=score.score,
                category=HealthCategory(score.category),
                formula=analysis.mode,
                components=score.details,
                observed_at=image.capture_date,
            )
        )
    analysis.model_name = segmenter.name
    analysis.status, analysis.completed_at = JobStatus.COMPLETED, utcnow()
    analysis.error_message = None
    db.session.commit()
    log.info("analysis %s completed in %.1f s", analysis_id, time.perf_counter() - t0)


def _fail(analysis: Analysis, exc: Exception) -> None:
    if isinstance(exc, JobTimeoutException):
        message, kind = FAILED_TIMEOUT, "timeout"
    elif isinstance(exc, arhs.NotEnoughReef):
        message, kind = str(exc), "not_enough_reef"
    elif isinstance(exc, (OSError, ValueError)) and "image" in str(exc).lower():
        message, kind = FAILED_IMAGE, "bad_image"
    else:
        message, kind = FAILED_GENERIC, type(exc).__name__
    # REL-8: timestamp (log record), job id and error type
    log.error("analysis %s failed (job %s, %s): %s", analysis.id, analysis.job_id, kind, exc,
              exc_info=exc)  # fmt: skip
    analysis = db.session.get(Analysis, analysis.id)
    analysis.status, analysis.completed_at = JobStatus.FAILED, utcnow()
    analysis.error_message = message
    db.session.commit()


def _uuid(value):
    import uuid

    return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))


def load_rgb(data: bytes) -> np.ndarray:
    try:
        img = PILImage.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(img)  # phone photos store rotation in EXIF
        return np.asarray(img.convert("RGB"))
    except Exception as exc:
        raise ValueError(f"image could not be decoded: {exc}") from exc


def encode(arr: np.ndarray, fmt: str, **kwargs) -> bytes:
    buf = io.BytesIO()
    PILImage.fromarray(arr).save(buf, fmt, **kwargs)
    return buf.getvalue()


def overlay(rgb: np.ndarray, mask: np.ndarray, alpha: float = 0.5) -> np.ndarray:
    colours = COLOR_LUT[mask].astype(np.float32)
    return (rgb.astype(np.float32) * (1 - alpha) + colours * alpha).astype(np.uint8)


def coverage(mask: np.ndarray) -> dict[str, float]:
    counts = np.bincount(mask.ravel(), minlength=NUM_CLASSES)[:NUM_CLASSES]
    pct = 100.0 * counts / max(int(counts.sum()), 1)
    return {k: round(float(p), 2) for k, p in zip(CLASS_KEYS, pct, strict=True)}


def process_image(analysis: Analysis, image, segmenter) -> dict:
    """Run one image through the pipeline; returns the Image fields to save."""
    rgb = load_rgb(storage.get_bytes(image.original_key))
    rgb = resize_long_side(rgb, current_app.config["PROCESSING_LONG_SIDE"])
    if segmenter.color_correction:
        rgb = color_correct(rgb)
    mask, confidence = segmenter.predict(rgb)

    base = image.original_key.rsplit("/", 1)[0]
    keys = {
        "preprocessed_key": f"{base}/preprocessed.jpg",
        "mask_key": f"{base}/mask.png",
        "overlay_key": f"{base}/overlay.jpg",
    }
    storage.put_bytes(keys["preprocessed_key"], encode(rgb, "JPEG", quality=90), "image/jpeg")
    storage.put_bytes(keys["mask_key"], encode(mask, "PNG"), "image/png")
    storage.put_bytes(keys["overlay_key"], encode(overlay(rgb, mask), "JPEG", quality=90),
                      "image/jpeg")  # fmt: skip
    return {
        **keys,
        "coverage": coverage(mask),
        "mean_confidence": round(float(confidence.mean()), 4),
    }
