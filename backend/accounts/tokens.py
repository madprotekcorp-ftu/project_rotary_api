"""Access JWTs (HS256, 60 min) and opaque rotating refresh tokens (30 days)."""

import hashlib
import secrets
import uuid
from datetime import timedelta

import jwt
from django.conf import settings
from django.db import transaction

from api.exceptions import ApiError
from api.utils import client_ip, now

from .models import RefreshToken


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def issue_access(subject_type: str, subject_id, role: str | None = None) -> str:
    issued = now()
    claims = {
        'sub': str(subject_id),
        'type': subject_type,
        'iat': int(issued.timestamp()),
        'exp': int((issued + timedelta(minutes=settings.ACCESS_TOKEN_MINUTES)).timestamp()),
        'jti': uuid.uuid4().hex,
        'iss': settings.JWT_ISSUER,
    }
    if role:
        claims['role'] = role
    return jwt.encode(claims, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_access(token: str) -> dict:
    return jwt.decode(
        token,
        settings.JWT_SECRET,
        algorithms=[settings.JWT_ALGORITHM],
        issuer=settings.JWT_ISSUER,
        leeway=30,
        options={'require': ['exp', 'sub', 'type']},
    )


def issue_refresh(subject_type: str, subject_id, request=None, family_id=None):
    raw = secrets.token_urlsafe(32)
    row = RefreshToken.objects.create(
        subject_type=subject_type,
        subject_id=subject_id,
        token_hash=_hash(raw),
        family_id=family_id or uuid.uuid4(),
        expires_at=now() + timedelta(days=settings.REFRESH_TOKEN_DAYS),
        last_used_ip=client_ip(request) if request else '',
        user_agent=(request.META.get('HTTP_USER_AGENT', '')[:255] if request else ''),
    )
    return raw, row


def issue_pair(subject_type: str, subject_id, role=None, request=None) -> dict:
    refresh, _ = issue_refresh(subject_type, subject_id, request)
    return {'access_token': issue_access(subject_type, subject_id, role), 'refresh_token': refresh}


def rotate(raw: str, expected_type: str, request):
    """Use a refresh token once: revoke it and issue its successor in the same family.

    Presenting a token that was already rotated is treated as theft and the
    whole family is revoked (reuse detection).
    """
    if not raw:
        raise ApiError('unauthorized')
    rejected = False
    # The error is raised after the transaction commits, so a reuse-triggered family revocation is kept.
    with transaction.atomic():
        row = RefreshToken.objects.select_for_update().filter(token_hash=_hash(raw)).first()
        if row is None or row.subject_type != expected_type:
            rejected = True
        elif row.revoked_at is not None:
            if row.replaced_by_id is not None:
                RefreshToken.objects.filter(family_id=row.family_id, revoked_at__isnull=True).update(revoked_at=now())
            rejected = True
        elif row.expires_at <= now():
            rejected = True
        else:
            new_raw, new_row = issue_refresh(row.subject_type, row.subject_id, request, family_id=row.family_id)
            row.revoked_at = now()
            row.replaced_by = new_row
            row.save(update_fields=['revoked_at', 'replaced_by', 'updated_at'])
    if rejected:
        raise ApiError('unauthorized')
    return new_row, new_raw


def revoke(raw: str, expected_type: str | None = None) -> None:
    if not raw:
        return
    qs = RefreshToken.objects.filter(token_hash=_hash(raw), revoked_at__isnull=True)
    if expected_type:
        qs = qs.filter(subject_type=expected_type)
    row = qs.first()
    if row:
        RefreshToken.objects.filter(family_id=row.family_id, revoked_at__isnull=True).update(revoked_at=now())


def revoke_all(subject_type: str, subject_id) -> None:
    RefreshToken.objects.filter(
        subject_type=subject_type, subject_id=subject_id, revoked_at__isnull=True
    ).update(revoked_at=now())
