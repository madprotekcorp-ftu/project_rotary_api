"""Write audit entries inside the same transaction as the change they describe."""

import json

from django.core.serializers.json import DjangoJSONEncoder

from api.utils import client_ip

from .models import AuditLog

_SECRET_KEYS = {'password', 'refresh_token', 'access_token', 'otp', 'code_hash', 'token_hash'}


def _clean(value):
    if value is None:
        return None
    data = json.loads(json.dumps(value, cls=DjangoJSONEncoder))
    if isinstance(data, dict):
        return {k: ('***' if k in _SECRET_KEYS else v) for k, v in data.items()}
    return data


def record(request, action, entity, entity_id='', summary='', before=None, after=None):
    user = getattr(request, 'user', None) if request else None
    is_admin = bool(request and getattr(request, 'auth', None) and request.auth.get('type') == 'admin')
    return AuditLog.objects.create(
        actor_type='admin' if is_admin else 'system',
        actor=user if is_admin else None,
        actor_name=getattr(user, 'name', '') if is_admin else 'System',
        actor_role=getattr(user, 'role', '') if is_admin else '',
        action=action,
        entity=entity,
        entity_id=str(entity_id or ''),
        summary=summary[:255],
        before=_clean(before),
        after=_clean(after),
        ip=client_ip(request) if request else '',
    )
