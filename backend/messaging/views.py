from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import SA_A
from api.exceptions import validation_error
from api.pagination import paginate
from audit.services import record

from .models import MessageLog, MessageTemplate
from .services import registration_recipient, send

AUTO_VARIABLES = {'name', 'reg_no'}


def template_out(t):
    return {'key': t.key, 'name': t.name, 'channel': t.channel, 'body': t.body,
            'whatsapp_template_name': t.whatsapp_template_name, 'variables': t.variables}


class TemplatesView(APIView):
    permission_classes = [SA_A]

    def get(self, request):
        return Response([template_out(t) for t in MessageTemplate.objects.exclude(key='otp').order_by('name')])


def log_out(m):
    return {'id': str(m.id), 'sent_at': m.sent_at or m.created_at, 'recipient_name': m.recipient_name, 'to': m.to,
            'channel': m.channel, 'template_key': m.template_key, 'status': m.status, 'error': m.error or None}


class MessagesView(APIView):
    permission_classes = [SA_A]

    def get(self, request):
        return paginate(request, MessageLog.objects.order_by('-created_at'), log_out)

    def post(self, request):
        from registrations.views import filtered_registrations

        d = request.data
        template = MessageTemplate.objects.filter(key=d.get('template_key')).exclude(key='otp').first()
        channels = [c for c in (d.get('channels') or []) if c in ('whatsapp', 'email', 'sms')]
        variables = d.get('variables') or {}
        errors = {}
        if template is None:
            errors['template_key'] = 'Choose a template'
        if not channels:
            errors['channels'] = 'Choose at least one channel'
        if not isinstance(variables, dict):
            errors['variables'] = 'Must be an object'
        elif template:
            for name in template.variables:
                if name not in AUTO_VARIABLES and not str(variables.get(name, '')).strip():
                    errors[f'variables.{name}'] = 'Fill in this value'
        if errors:
            raise validation_error(errors)
        filters = ((d.get('audience') or {}).get('filters') or {})
        allowed = {k: v for k, v in filters.items() if k in ('status', 'payment_status', 'city') and v}
        queued = 0
        for reg in filtered_registrations(allowed):
            queued += send(template.key, channels, registration_recipient(reg),
                           {**variables, 'reg_no': reg.reg_no or ''}, registration=reg)
        record(request, 'message.send', 'message', template.key, f'Sent {template.name} ({queued} messages)',
               after={'filters': allowed, 'channels': channels, 'queued': queued})
        return Response({'queued': queued})
