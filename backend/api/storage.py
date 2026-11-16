"""File storage.

Private files (photos, ID proofs, payment acknowledgements, PDFs) live under
PRIVATE_MEDIA_ROOT and are only reachable through signed URLs with an expiry
(10 minutes by default). Public files (site images, logos) live under
MEDIA_ROOT and are served at MEDIA_URL.

Production will swap this module for S3-compatible storage (PD-06) behind the
same functions.
"""

import time
import uuid
from pathlib import Path

from django.conf import settings
from django.core import signing

_SALT = 'mrs-hosur.private-file'


def _safe_path(root: Path, key: str) -> Path:
    path = (root / key).resolve()
    if root.resolve() not in path.parents:
        raise ValueError('Invalid storage key')
    return path


def save_private(key: str, data: bytes) -> str:
    path = _safe_path(Path(settings.PRIVATE_MEDIA_ROOT), key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return key


def read_private(key: str) -> bytes:
    return _safe_path(Path(settings.PRIVATE_MEDIA_ROOT), key).read_bytes()


def open_private(key: str):
    return _safe_path(Path(settings.PRIVATE_MEDIA_ROOT), key).open('rb')


def private_exists(key: str) -> bool:
    try:
        return _safe_path(Path(settings.PRIVATE_MEDIA_ROOT), key).exists()
    except ValueError:
        return False


def delete_private(key: str) -> None:
    try:
        _safe_path(Path(settings.PRIVATE_MEDIA_ROOT), key).unlink(missing_ok=True)
    except ValueError:
        pass


def signed_url(key: str, seconds: int | None = None, mime: str | None = None) -> str:
    seconds = seconds or settings.SIGNED_URL_SECONDS
    token = signing.dumps({'k': key, 'e': int(time.time()) + seconds, 'm': mime or ''}, salt=_SALT)
    return f'{settings.API_PUBLIC_URL}/api/v1/files/s/{token}'


def resolve_signed(token: str):
    """Return (key, mime) for a valid, unexpired token; otherwise None."""
    try:
        data = signing.loads(token, salt=_SALT)
    except signing.BadSignature:
        return None
    if int(data.get('e', 0)) < int(time.time()):
        return None
    return data.get('k'), data.get('m') or None


def save_public(folder: str, data: bytes, ext: str) -> str:
    key = f'{folder}/{uuid.uuid4().hex}.{ext}'
    path = _safe_path(Path(settings.MEDIA_ROOT), key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return f'{settings.API_PUBLIC_URL}{settings.MEDIA_URL}{key}'
