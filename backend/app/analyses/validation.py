"""Upload validation (FR5.3-FR5.5, SEC-9). Messages name the field and say how to fix it (USE-5).

Files are checked by their content (Pillow decodes the header), never by the file name, and
are only ever read as image data - nothing uploaded is executed.
"""

import io
from dataclasses import dataclass
from datetime import date

from PIL import Image as PILImage
from PIL import ImageOps, UnidentifiedImageError
from werkzeug.datastructures import FileStorage

MAX_BYTES = 20 * 1024 * 1024
MIN_SIDE = 512
FORMATS = {"JPEG": ("image/jpeg", "jpg"), "PNG": ("image/png", "png")}
NOT_AN_IMAGE = (
    "This file is not a readable JPEG or PNG image. Videos and other files are not accepted."
)
RULES_TEXT = "JPEG or PNG, up to 20 MB, at least 512 × 512 px"


class UploadError(Exception):
    def __init__(self, errors: dict[str, str]):
        super().__init__(errors)
        self.errors = errors


@dataclass
class CheckedImage:
    data: bytes
    filename: str
    content_type: str
    ext: str
    width: int
    height: int


def check_image(file: FileStorage | None) -> CheckedImage:
    """Raises ValueError with a user-facing message when the file is not acceptable."""
    if file is None or not file.filename:
        raise ValueError("Please choose an image.")
    data = file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("This file is larger than 20 MB. Please choose a smaller image.")
    if not data:
        raise ValueError("This file is empty. Please choose a JPEG or PNG image.")
    try:
        with PILImage.open(io.BytesIO(data)) as img:
            fmt = img.format
            img.verify()  # detects truncated / corrupt files
        with PILImage.open(io.BytesIO(data)) as img:
            width, height = ImageOps.exif_transpose(img).size
    except (UnidentifiedImageError, PILImage.DecompressionBombError, OSError, SyntaxError):
        raise ValueError(NOT_AN_IMAGE) from None
    if fmt not in FORMATS:
        raise ValueError(f"{fmt} images are not accepted. Please upload a JPEG or PNG image.")
    if width < MIN_SIDE or height < MIN_SIDE:
        raise ValueError(
            f"This image is {width} × {height} px. Images must be at least 512 × 512 px."
        )
    content_type, ext = FORMATS[fmt]
    name = file.filename.replace("\\", "/").rsplit("/", 1)[-1][:255]
    return CheckedImage(data, name, content_type, ext, width, height)


def parse_date(value: str | None, label: str = "Capture date") -> date:
    if not value or not value.strip():
        raise ValueError(f"{label} is required.")
    try:
        d = date.fromisoformat(value.strip())
    except ValueError:
        raise ValueError(f"{label} must be a valid date (YYYY-MM-DD).") from None
    if d > date.today():
        raise ValueError(f"{label} cannot be in the future.")
    return d


def parse_location(value: str | None) -> str:
    name = " ".join((value or "").split())
    if not name:
        raise ValueError("Location is required. Choose a previous location or type a new name.")
    if len(name) > 120:
        raise ValueError("Location must be at most 120 characters.")
    return name


def parse_depth(value: str | None) -> float | None:
    if value is None or not value.strip():
        return None
    try:
        depth = float(value)
    except ValueError:
        raise ValueError("Depth must be a number in meters, e.g. 5 or 7.5.") from None
    if depth < 0 or depth != depth:  # NaN check
        raise ValueError("Depth cannot be negative.")
    if depth > 1000:
        raise ValueError("Depth must be at most 1000 m.")
    return round(depth, 2)


def validate_upload(form, files) -> dict:
    """Validate a whole submission; collects every field error at once (UI-14)."""
    errors: dict[str, str] = {}

    def attempt(field, fn, *args):
        try:
            return fn(*args)
        except ValueError as exc:
            errors[field] = str(exc)

    mode = form.get("mode", "single")
    if mode not in ("single", "paired"):
        raise UploadError({"mode": "Choose single image or image pair."})
    out = {
        "mode": mode,
        "location": attempt("location", parse_location, form.get("location")),
        "depth": attempt("depth", parse_depth, form.get("depth")),
    }
    if mode == "single":
        out["images"] = {
            "single": (
                attempt("image", check_image, files.get("image")),
                attempt("capture_date", parse_date, form.get("capture_date")),
            )
        }
    else:
        t1 = attempt("image_t1", check_image, files.get("image_t1"))
        t2 = attempt("image_t2", check_image, files.get("image_t2"))
        d1 = attempt("capture_date_t1", parse_date, form.get("capture_date_t1"), "T1 date")
        d2 = attempt("capture_date_t2", parse_date, form.get("capture_date_t2"), "T2 date")
        if d1 and d2 and d1 >= d2:
            errors["capture_date_t2"] = "The T2 date must be later than the T1 date."
        out["images"] = {"t1": (t1, d1), "t2": (t2, d2)}
    if errors:
        raise UploadError(errors)
    return out
