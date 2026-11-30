"""
Private storage for KYC documents, read back only through the API, by the owner or a reviewing
admin (apps/kyc/views.py). With Cloudinary set up (needed on a host without a lasting disk, like
Vercel) a document is an `authenticated` Cloudinary file, which no public URL serves and the API
downloads with a signed link; otherwise a local directory that no URL serves.
"""

import logging
import urllib.request
import uuid
from pathlib import Path
from typing import Any

from django.conf import settings

from apps.uploads.metadata import strip_metadata
from apps.uploads.storage import CONTENT_TYPES as IMAGE_TYPES
from apps.uploads.storage import cloudinary_enabled, configure_cloudinary, detect_image_type
from common.api import ApiError

logger = logging.getLogger(__name__)

# A stored name that starts with this is a Cloudinary file (the rest is its public id).
CLOUD = "cld:"
DOWNLOAD_TIMEOUT_SECONDS = 15
MAX_NAME = 80  # KycDocument.file_name

CONTENT_TYPES = {"pdf": "application/pdf", **IMAGE_TYPES}


def _cloudinary() -> Any:
    """The Cloudinary SDK, set up with this account."""
    import cloudinary.uploader
    import cloudinary.utils

    configure_cloudinary()
    return cloudinary


def _dir() -> Path:
    path = Path(settings.PRIVATE_UPLOAD_DIR) / "kyc"
    path.mkdir(parents=True, exist_ok=True)
    return path


def detect(data: bytes) -> str | None:
    if data[:5] == b"%PDF-":
        return "pdf"
    return detect_image_type(data)


def save(data: bytes) -> tuple[str, str]:
    """(file name, content type). Type from the bytes; photos lose their metadata."""
    if len(data) > settings.MAX_DOCUMENT_BYTES:
        raise ApiError(413, "Documents must be 5 MB or smaller", code="LIMIT_FILE_SIZE")
    kind = detect(data)
    if kind is None:
        raise ApiError(415, "Upload a PDF, JPEG, PNG or WebP file", code="UNSUPPORTED_MEDIA_TYPE")
    if kind != "pdf":
        try:
            data = strip_metadata(data, kind)
        except ValueError:
            raise ApiError(
                415, "This file is damaged. Try another one.", code="UNSUPPORTED_MEDIA_TYPE"
            ) from None
    name = f"{uuid.uuid4()}.{kind}"
    if cloudinary_enabled():
        public_id = f"{settings.CLOUDINARY_FOLDER}/kyc/{name}"
        if len(CLOUD + public_id) > MAX_NAME:  # a long folder name: keep within the column
            public_id = f"kyc/{name}"
        _cloudinary().uploader.upload(
            data, public_id=public_id, resource_type="raw", type="authenticated", overwrite=False
        )
        return CLOUD + public_id, CONTENT_TYPES[kind]
    with open(_dir() / name, "xb") as f:
        f.write(data)
    return name, CONTENT_TYPES[kind]


def _local(name: str) -> Path:
    return _dir() / Path(name).name  # never outside the directory


def read(name: str) -> bytes | None:
    """The document's bytes, or None when it is gone (or Cloudinary can't be reached)."""
    if not name.startswith(CLOUD):
        path = _local(name)
        return path.read_bytes() if path.is_file() else None
    url = _cloudinary().utils.private_download_url(
        name.removeprefix(CLOUD), "", resource_type="raw", type="authenticated"
    )
    try:
        with urllib.request.urlopen(url, timeout=DOWNLOAD_TIMEOUT_SECONDS) as response:  # noqa: S310
            return bytes(response.read())
    except Exception:
        logger.warning("Could not download a KYC document", exc_info=True)
        return None


def delete(name: str) -> None:
    if not name.startswith(CLOUD):
        _local(name).unlink(missing_ok=True)
        return
    try:
        _cloudinary().uploader.destroy(
            name.removeprefix(CLOUD), resource_type="raw", type="authenticated", invalidate=True
        )
    except Exception:
        logger.warning("Could not delete a KYC document", exc_info=True)
