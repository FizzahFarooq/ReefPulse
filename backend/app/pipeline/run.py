"""The analysis job executed by the RQ worker (FR5.6-FR5.9, REL-3/4/7/8).

    run_analysis(analysis_id)   entry point enqueued by the API

Single: original from MinIO -> resize (+ colour correction) -> segment -> mask + overlay +
class coverage -> files back to MinIO -> 3-weight ARHS.
Paired (Module 4): T1 + T2 resized -> T2 aligned to T1 (FR5.13, fails with a clear message if
unreliable) -> both segmented in T1's frame -> change map + statistics (FR7.2-7.5, FR7.9) ->
heatmap -> 4-weight ARHS on T2 + signed change.
Database rows are updated only at the end, in one transaction, so a result is saved completely or
not at all (REL-4).
"""

import io
import logging
import time

import numpy as np
from flask import current_app, has_app_context
from PIL import Image as PILImage
from PIL import ImageOps
from reefpulse_ml import change as cd
from reefpulse_ml.classes import CLASS_COLORS, CLASS_KEYS, NUM_CLASSES
from reefpulse_ml.preprocessing import color_correct, resize_long_side
from rq.timeouts import JobTimeoutException

from .. import arhs, storage
from ..extensions import db
from ..models import (
    Analysis,
    AnalysisMode,
    ArhsRecord,
    HealthCategory,
    ImageRole,
    JobStatus,
    utcnow,
)
from .segmenter import get_segmenter

log = logging.getLogger(__name__)

FAILED_GENERIC = "The analysis could not be completed. Please try again."
FAILED_TIMEOUT = "The analysis took longer than 5 minutes and was stopped. Please try again."
FAILED_IMAGE = "The image could not be read. Please upload a different JPEG or PNG file."
FAILED_ALIGNMENT = (
    "The two images could not be lined up reliably, so changes cannot be measured. "
    "Please upload T1 and T2 images of the same spot taken from a similar viewpoint."
)

COLOR_LUT = np.zeros((256, 3), dtype=np.uint8)
COLOR_LUT[:NUM_CLASSES] = CLASS_COLORS  # 255 (outside the aligned area) stays black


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
        if analysis.mode == AnalysisMode.SINGLE:
            image = analysis.images[0]
            fields, _ = segment_and_store(image, load_resized(image), segmenter)
            results, change = [(image, fields)], None
            score = arhs.score_single(fields["coverage"])
        else:
            results, change = process_pair(analysis, segmenter)
            t2_fields = results[1][1]
            score = arhs.score_paired(t2_fields["coverage"], change["stats"]["arhs_change"])
        observed = results[-1][0].capture_date  # T2 date for pairs (trends, FR9)
    except Exception as exc:  # noqa: BLE001 - every failure must end as a Failed job
        db.session.rollback()
        _fail(analysis, exc)
        return

    for image, fields in results:  # REL-4: everything in one commit
        for k, v in fields.items():
            setattr(image, k, v)
    if change is not None:
        analysis.change_stats, analysis.change_map_key = change["stats"], change["map_key"]
    db.session.add(
        ArhsRecord(
            analysis_id=analysis.id,
            user_id=analysis.user_id,
            location_id=analysis.location_id,
            score=score.score,
            category=HealthCategory(score.category),
            formula=analysis.mode,
            components=score.details,
            observed_at=observed,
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
    elif isinstance(exc, cd.AlignmentError):
        message, kind = FAILED_ALIGNMENT, "alignment"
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
    """Class percentages; pixels outside the aligned area (255) are not counted."""
    counts = np.bincount(mask.ravel(), minlength=256)[:NUM_CLASSES]
    pct = 100.0 * counts / max(int(counts.sum()), 1)
    return {k: round(float(p), 2) for k, p in zip(CLASS_KEYS, pct, strict=True)}


def load_resized(image) -> np.ndarray:
    rgb = load_rgb(storage.get_bytes(image.original_key))
    return resize_long_side(rgb, current_app.config["PROCESSING_LONG_SIDE"])


def _folder(image) -> str:
    return image.original_key.rsplit("/", 1)[0]


def segment_and_store(image, rgb: np.ndarray, segmenter, valid: np.ndarray | None = None):
    """Segment one (already resized / aligned) image, store its files; returns (fields, mask).

    `valid` marks the pixels that hold image content after alignment; the rest get class 255.
    """
    if segmenter.color_correction:
        rgb = color_correct(rgb)
    mask, confidence = segmenter.predict(rgb)
    if valid is not None:
        mask = mask.copy()
        mask[~valid] = 255
        confidence = confidence[valid]

    base = _folder(image)
    keys = {"mask_key": f"{base}/mask.png", "overlay_key": f"{base}/overlay.jpg"}
    if valid is None:
        keys["preprocessed_key"] = f"{base}/preprocessed.jpg"
        storage.put_bytes(keys["preprocessed_key"], encode(rgb, "JPEG", quality=90), "image/jpeg")
    storage.put_bytes(keys["mask_key"], encode(mask, "PNG"), "image/png")
    storage.put_bytes(keys["overlay_key"], encode(overlay(rgb, mask), "JPEG", quality=90),
                      "image/jpeg")  # fmt: skip
    fields = {
        **keys,
        "coverage": coverage(mask),
        "mean_confidence": round(float(confidence.mean()), 4) if confidence.size else None,
    }
    return fields, mask


def process_pair(analysis: Analysis, segmenter):
    """Module 4: align T2 to T1, segment both in T1's frame, detect change, draw the heatmap."""
    t1 = next(i for i in analysis.images if i.role == ImageRole.T1)
    t2 = next(i for i in analysis.images if i.role == ImageRole.T2)
    rgb1, rgb2 = load_resized(t1), load_resized(t2)

    aligned = cd.align(rgb1, rgb2)  # raises AlignmentError -> clear Failed message (FR5.13)
    warped = aligned.warped.copy()
    warped[~aligned.valid] = 0

    f1, m1 = segment_and_store(t1, rgb1, segmenter)
    f2, m2 = segment_and_store(t2, warped, segmenter, valid=aligned.valid)
    t2_base = _folder(t2)
    f2["preprocessed_key"] = f"{t2_base}/preprocessed.jpg"  # as uploaded (resized, not aligned)
    f2["aligned_key"] = f"{t2_base}/aligned.jpg"
    storage.put_bytes(f2["preprocessed_key"], encode(rgb2, "JPEG", quality=90), "image/jpeg")
    storage.put_bytes(f2["aligned_key"], encode(warped, "JPEG", quality=90), "image/jpeg")

    change = cd.classify_change(m1, m2, aligned.valid)
    stats = cd.change_stats(m1, m2, change)
    stats["alignment"] = aligned.stats

    base = t1.original_key.rsplit("/", 2)[0] + "/change"
    map_key = f"{base}/heatmap.png"
    storage.put_bytes(map_key, encode(cd.render_heatmap(rgb1, change), "PNG"), "image/png")
    storage.put_bytes(f"{base}/change.png", encode(change, "PNG"), "image/png")  # class ids
    return [(t1, f1), (t2, f2)], {"stats": stats, "map_key": map_key}
