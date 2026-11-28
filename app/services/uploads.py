"""Secure image upload validation and storage."""

from pathlib import Path
import uuid
from PIL import Image, UnidentifiedImageError
from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename

ALLOWED_FORMATS = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}


def save_validated_image(file_storage: FileStorage, upload_dir: str, allowed_extensions: set[str]) -> str:
    """Validate an uploaded image via extension and Pillow header/body verification, then save safely.

    Returns the generated safe filename (relative to upload_dir).
    """
    if not file_storage or not file_storage.filename:
        raise ValueError("No image file provided.")

    original_name = secure_filename(file_storage.filename)
    if "." not in original_name:
        raise ValueError("Image filename must have an extension (.png, .jpg, .jpeg, .webp).")

    ext = original_name.rsplit(".", 1)[1].lower()
    if ext not in allowed_extensions:
        raise ValueError("Unsupported image type. Allowed formats: png, jpg, jpeg, webp.")

    # Verify image integrity with Pillow
    file_storage.stream.seek(0)
    try:
        with Image.open(file_storage.stream) as img:
            img.verify()
        file_storage.stream.seek(0)
        with Image.open(file_storage.stream) as img_reopened:
            fmt = (img_reopened.format or "").upper()
            if fmt not in ALLOWED_FORMATS:
                raise ValueError("Uploaded file is not a valid PNG, JPEG, or WEBP image.")
            safe_ext = ALLOWED_FORMATS[fmt]
            target_dir = Path(upload_dir)
            target_dir.mkdir(parents=True, exist_ok=True)
            filename = f"{uuid.uuid4().hex}.{safe_ext}"
            dest_path = target_dir / filename
            # Re-encode clean image data to strip any malformed payloads or trailing bytes
            rgb_or_rgba = img_reopened.convert("RGB") if safe_ext == "jpg" else img_reopened
            rgb_or_rgba.save(dest_path)
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise ValueError("Uploaded file could not be verified as a valid image.") from exc

    return filename
