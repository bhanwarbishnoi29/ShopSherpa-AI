"""Private uploads: images and merchant documents. The content decides the type, not the file name."""
import io
from uuid import UUID

from PIL import Image, UnidentifiedImageError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, invalid
from app.integrations.storage import get_storage
from app.models import StoredFile

_IMAGE = {"JPEG": ("jpg", "image/jpeg"), "PNG": ("png", "image/png")}


def save(db: Session, org_id: UUID, kind: str, file_name: str, content: bytes) -> StoredFile:
    limit = get_settings().max_upload_mb
    if len(content) > limit * 1024 * 1024:
        raise AppError(413, "FILE_TOO_LARGE", f"The file is larger than {limit} MB")
    if kind == "merchant_document" and content.startswith(b"%PDF-"):
        extension, content_type = "pdf", "application/pdf"
    else:
        extension, content_type, content = _clean_image(content, kind)
    row = StoredFile(org_id=org_id, kind=kind, content_type=content_type, file_name=file_name[-200:] or "file",
                     size=len(content), storage_key=get_storage().save(f"files/{org_id}", extension, content))
    db.add(row)
    db.flush()
    return row


def _clean_image(content: bytes, kind: str) -> tuple[str, str, bytes]:
    """Opens and saves the picture again. That proves it is one, and removes hidden data such as GPS position."""
    try:
        with Image.open(io.BytesIO(content)) as image:
            if image.format not in _IMAGE or image.width * image.height > 40_000_000:
                raise invalid("INVALID_FILE", "Use a JPG or PNG picture of normal size", "file")
            if kind == "product_image" and max(image.size) < 800:
                raise invalid("IMAGE_TOO_SMALL", "The picture needs at least 800 pixels on its longer side", "file")
            extension, content_type = _IMAGE[image.format]
            out = io.BytesIO()
            clean = image.convert("RGB") if image.format == "JPEG" else image.copy()
            clean.info = {}
            clean.save(out, image.format)
            return extension, content_type, out.getvalue()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise invalid("INVALID_FILE", "Use a JPG or PNG picture" + (", or a PDF" if kind == "merchant_document" else ""),
                      "file") from exc


def read(row: StoredFile) -> bytes:
    return get_storage().read(row.storage_key)
