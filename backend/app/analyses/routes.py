"""Module 2 / M5 - uploads, analysis jobs and their images.

POST /api/analyses                         upload (multipart) -> 202 + analysis, job queued
GET  /api/analyses?limit=6                 newest first, own uploads only (FR5.10, FR5.12)
GET  /api/analyses/<id>                    status + results (polled by the UI, FR5.8)
POST /api/analyses/<id>/retry              resubmit a failed job, same images + metadata (REL-10)
GET  /api/analyses/<id>/images/<role>/<kind>   original | preprocessed | overlay | mask | thumbnail
GET  /api/locations                        the user's previous locations (FR5.5)
GET  /api/classes                          class names + colours (UI-4)

Another user's analysis always answers 404, so ids cannot even be confirmed to exist (SEC-2).
"""

import io
import logging
import uuid

from flask import Blueprint, abort, request, send_file
from flask_login import current_user, login_required
from PIL import Image as PILImage
from PIL import ImageOps
from reefpulse_ml.classes import CLASSES

from .. import jobs, storage
from ..extensions import db, limiter
from ..models import Analysis, AnalysisMode, Image, ImageRole, JobStatus, Location
from .validation import RULES_TEXT, UploadError, validate_upload

log = logging.getLogger(__name__)
bp = Blueprint("analyses", __name__, url_prefix="/api")

IMAGE_KINDS = {
    "original": "original_key",
    "preprocessed": "preprocessed_key",
    "overlay": "overlay_key",
    "mask": "mask_key",
    "thumbnail": "thumbnail_key",
}
CLASS_INFO = [
    {"id": i, "key": k, "name": n, "color": "#{:02x}{:02x}{:02x}".format(*c)}
    for i, k, n, c in CLASSES
]


# --- serialisation ----------------------------------------------------------------------------


def image_url(analysis: Analysis, image: Image, kind: str) -> str | None:
    if getattr(image, IMAGE_KINDS[kind]) is None:
        return None
    return f"/api/analyses/{analysis.id}/images/{image.role.value}/{kind}"


def image_dict(analysis: Analysis, image: Image, full: bool) -> dict:
    d = {
        "role": image.role.value,
        "file_name": image.original_filename,
        "capture_date": image.capture_date.isoformat(),
        "depth_m": image.depth_m,
        "width": image.width,
        "height": image.height,
        "thumbnail_url": image_url(analysis, image, "thumbnail"),
    }
    if full:
        d["urls"] = {k: image_url(analysis, image, k) for k in IMAGE_KINDS}
        d["coverage"] = (
            [{**c, "percent": image.coverage.get(c["key"], 0.0)} for c in CLASS_INFO]
            if image.coverage
            else None
        )
        d["mean_confidence"] = image.mean_confidence
    return d


def analysis_dict(a: Analysis, full: bool = False) -> dict:
    order = {ImageRole.SINGLE: 0, ImageRole.T1: 1, ImageRole.T2: 2}
    images = sorted(a.images, key=lambda i: order[i.role])
    return {
        "id": str(a.id),
        "mode": a.mode.value,
        "status": a.status.value,
        "error_message": a.error_message,
        "location": a.location.name,
        "created_at": a.created_at.isoformat(),
        "completed_at": a.completed_at.isoformat() if a.completed_at else None,
        "model_name": a.model_name,
        "arhs": (
            {"score": a.arhs.score, "category": a.arhs.category.value} if a.arhs else None
        ),  # Phase 3
        "images": [image_dict(a, i, full) for i in images],
    }


def own_analysis(analysis_id: str) -> Analysis:
    try:
        key = uuid.UUID(analysis_id)
    except ValueError:
        abort(404)
    a = db.session.get(Analysis, key)
    if a is None or a.user_id != current_user.id:
        abort(404)
    return a


# --- endpoints ---------------------------------------------------------------------------------


@bp.get("/classes")
def classes():
    return {"classes": CLASS_INFO}


@bp.get("/locations")
@login_required
def locations():
    rows = Location.query.filter_by(user_id=current_user.id).order_by(Location.name_key).all()
    return {"locations": [{"id": r.id, "name": r.name} for r in rows]}


def get_or_create_location(name: str) -> Location:
    key = Location.key(name)
    loc = Location.query.filter_by(user_id=current_user.id, name_key=key).first()
    if loc is None:
        loc = Location(user_id=current_user.id, name=name, name_key=key)
        db.session.add(loc)
        db.session.flush()
    return loc


def thumbnail(data: bytes) -> bytes:
    with PILImage.open(io.BytesIO(data)) as img:
        img = ImageOps.exif_transpose(img).convert("RGB")
        img.thumbnail((480, 480))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=85)
        return buf.getvalue()


@bp.post("/analyses")
@login_required
@limiter.limit("30 per hour", key_func=lambda: f"upload:{current_user.get_id()}")
def create_analysis():
    try:
        data = validate_upload(request.form, request.files)
    except UploadError as err:
        return {
            "message": "Please correct the highlighted fields.",
            "errors": {k: [v] for k, v in err.errors.items()},
            "rules": RULES_TEXT,
        }, 400

    analysis = Analysis(
        id=uuid.uuid4(),
        user_id=current_user.id,
        location=get_or_create_location(data["location"]),
        mode=AnalysisMode(data["mode"]),
        status=JobStatus.QUEUED,
    )
    db.session.add(analysis)
    prefix = f"{storage.user_prefix(current_user.id)}analyses/{analysis.id}"
    try:
        for role, (img, capture_date) in data["images"].items():
            base = f"{prefix}/{role}"
            original_key, thumb_key = f"{base}/original.{img.ext}", f"{base}/thumbnail.jpg"
            storage.put_bytes(original_key, img.data, img.content_type)  # kept unaltered (FR5.7)
            storage.put_bytes(thumb_key, thumbnail(img.data), "image/jpeg")
            analysis.images.append(
                Image(
                    role=ImageRole(role),
                    original_filename=img.filename,
                    content_type=img.content_type,
                    size_bytes=len(img.data),
                    width=img.width,
                    height=img.height,
                    capture_date=capture_date,
                    depth_m=data["depth"],
                    original_key=original_key,
                    thumbnail_key=thumb_key,
                )
            )
        db.session.commit()  # saved before queueing so the worker can always find it
    except Exception:
        db.session.rollback()
        log.exception("upload storage failed")
        return {"message": "Your image could not be saved right now. Please try again."}, 503

    try:
        jobs.enqueue(analysis)
    except Exception:  # Redis down: the upload is kept and can be resubmitted (REL-10)
        log.exception("could not queue analysis %s", analysis.id)
        analysis.status = JobStatus.FAILED
        analysis.error_message = "The analysis could not be started. Please try again."
    db.session.commit()
    return {"analysis": analysis_dict(analysis)}, 202


@bp.get("/analyses")
@login_required
def list_analyses():
    jobs.expire_stale_jobs(current_user.id)
    limit = min(max(request.args.get("limit", 6, type=int), 1), 100)
    rows = (
        Analysis.query.filter_by(user_id=current_user.id)
        .order_by(Analysis.created_at.desc())
        .limit(limit)
        .all()
    )
    total = Analysis.query.filter_by(user_id=current_user.id).count()
    return {"analyses": [analysis_dict(a) for a in rows], "total": total}


@bp.get("/analyses/<analysis_id>")
@login_required
def get_analysis(analysis_id):
    jobs.expire_stale_jobs(current_user.id)
    return {"analysis": analysis_dict(own_analysis(analysis_id), full=True)}


@bp.post("/analyses/<analysis_id>/retry")
@login_required
def retry_analysis(analysis_id):
    a = own_analysis(analysis_id)
    if a.status != JobStatus.FAILED:
        return {"message": "Only a failed analysis can be resubmitted."}, 409
    a.status, a.error_message = JobStatus.QUEUED, None
    a.started_at = a.completed_at = None
    try:
        jobs.enqueue(a)
    except Exception:
        log.exception("could not re-queue analysis %s", a.id)
        db.session.rollback()
        return {"message": "The analysis could not be started. Please try again later."}, 503
    db.session.commit()
    return {"analysis": analysis_dict(a, full=True)}, 202


@bp.get("/analyses/<analysis_id>/images/<role>/<kind>")
@login_required
def analysis_image(analysis_id, role, kind):
    a = own_analysis(analysis_id)
    image = next((i for i in a.images if i.role.value == role), None)
    if image is None or kind not in IMAGE_KINDS:
        abort(404)
    key = getattr(image, IMAGE_KINDS[kind])
    if key is None:
        abort(404)
    mimetype = (
        image.content_type
        if kind == "original"
        else ("image/png" if key.endswith(".png") else "image/jpeg")
    )
    return send_file(io.BytesIO(storage.get_bytes(key)), mimetype=mimetype)
