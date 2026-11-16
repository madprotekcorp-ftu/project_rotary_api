"""Field rules shared by several endpoints (they mirror the frontend rules)."""

import re

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email

MOBILE_RE = re.compile(r'^[6-9]\d{9}$')


def is_mobile(value) -> bool:
    return bool(MOBILE_RE.match(str(value or '')))


def is_email(value) -> bool:
    try:
        validate_email(str(value or ''))
        return True
    except DjangoValidationError:
        return False


def is_https_url(value) -> bool:
    return isinstance(value, str) and value.startswith('https://') and len(value) <= 1000


def is_http_url(value) -> bool:
    return isinstance(value, str) and (value.startswith('https://') or value.startswith('http://')) and len(value) <= 1000


def clean_instagram(value: str) -> str:
    text = (value or '').strip()
    text = re.sub(r'^(https?://)?(www\.)?instagram\.com/', '', text, flags=re.IGNORECASE)
    text = text.strip('/').lstrip('@').split('?')[0].strip('/')
    return text


def word_count(text: str) -> int:
    return len((text or '').split())
