from rest_framework.views import APIView

from accounts.permissions import SA_ONLY
from api.pagination import paginate
from api.utils import apply_date_range

from .models import AuditLog


def serialize_entry(row):
    return {
        'id': str(row.id),
        'created_at': row.created_at,
        'actor': {'name': row.actor_name, 'role': row.actor_role},
        'action': row.action,
        'summary': row.summary,
        'entity': row.entity,
        'entity_id': row.entity_id,
        'ip': row.ip,
    }


class AuditLogView(APIView):
    permission_classes = [SA_ONLY]

    def get(self, request):
        qs = AuditLog.objects.order_by('-created_at')
        actor = request.query_params.get('actor', '').strip()
        action = request.query_params.get('action', '').strip()
        if actor:
            qs = qs.filter(actor_name__icontains=actor)
        if action:
            qs = qs.filter(action__startswith=action)
        qs = apply_date_range(qs, 'created_at', request)
        return paginate(request, qs, serialize_entry)
