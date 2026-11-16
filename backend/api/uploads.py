"""Upload checks: real type by content (magic bytes), size, image clean-up.

Photos and other images are decoded, rotated upright, resized to at most
2000 px and re-encoded as JPEG, which drops EXIF/GPS metadata.
"""

import io

import filetype
from django.conf import settings
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

from .exceptions import validation_error

register_heif_opener()

IMAGE_TYPES = {'jpg', 'png', 'heic', 'webp'}

ALLOWED = {
    # Registration files (backend spec "Files"); HEIC ID proofs accepted and converted (assumption A-10).
    'photo': {'jpg', 'png', 'heic', 'webp'},
    'id_proof': {'jpg', 'png', 'heic', 'pdf'},
    'payment_ack': {'jpg', 'png', 'pdf'},
    # Public site images and sponsor logos.
    'public_image': {'jpg', 'png', 'webp'},
}


def _detect(data: bytes):
    kind = filetype.guess(data)
    if kind is None:
        return None
    ext = kind.extension
    if ext in ('jpeg',):
        ext = 'jpg'
    if ext == 'heif':
        ext = 'heic'
    return ext


def read_upload(uploaded, purpose: str):
    """Validate an uploaded file and return (bytes, ext, mime)."""
    if uploaded is None:
        raise validation_error({'file': 'Please choose a file'})
    if uploaded.size > settings.MAX_UPLOAD_BYTES:
        raise validation_error({'file': 'The file is larger than 10 MB'})
    data = uploaded.read()
    if len(data) > settings.MAX_UPLOAD_BYTES:
        raise validation_error({'file': 'The file is larger than 10 MB'})
    ext = _detect(data)
    allowed = ALLOWED[purpose]
    if ext not in allowed:
        nice = ', '.join(sorted(e.upper() for e in allowed))
        raise validation_error({'file': f'This file type is not allowed. Use {nice}'})
    if ext == 'pdf':
        if not data.startswith(b'%PDF-'):
            raise validation_error({'file': 'This PDF file is not valid'})
        return data, 'pdf', 'application/pdf'
    return clean_image(data), 'jpg', 'image/jpeg'


def clean_image(data: bytes, max_px: int = 2000) -> bytes:
    try:
        with Image.open(io.BytesIO(data)) as probe:
            probe.verify()
        image = Image.open(io.BytesIO(data))
        image = ImageOps.exif_transpose(image)
        if image.mode not in ('RGB', 'L'):
            image = image.convert('RGB')
        image.thumbnail((max_px, max_px))
        out = io.BytesIO()
        image.save(out, format='JPEG', quality=85, optimize=True)
        return out.getvalue()
    except Exception:  # noqa: BLE001 - any decode failure means an invalid image
        raise validation_error({'file': 'This image could not be read'})
