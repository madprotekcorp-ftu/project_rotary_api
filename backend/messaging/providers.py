"""Message providers.

Development uses mocks only (no external calls):
  * WhatsApp  -> MockWhatsApp: logs the message and returns a fake provider id.
  * Email     -> Django console email backend.
  * SMS       -> ConsoleSms: prints to the server log (OTP codes appear here in development).

The real Meta WhatsApp Cloud API, email provider and MSG91 SMS providers are
added later behind the same `send()` signature (External Integration Pending).
"""

import logging
import uuid
from dataclasses import dataclass

from django.conf import settings
from django.core.mail import EmailMessage

logger = logging.getLogger('mrs_hosur')


@dataclass
class SendResult:
    ok: bool
    provider_id: str = ''
    error: str = ''


class MockWhatsApp:
    channel = 'whatsapp'

    def send(self, to, template_key, body, attachments=None):
        provider_id = f'mock-wa-{uuid.uuid4().hex[:16]}'
        logger.info('[MOCK WHATSAPP] to=%s template=%s id=%s\n%s', to, template_key, provider_id, body)
        return SendResult(True, provider_id)


class ConsoleEmail:
    channel = 'email'

    def send(self, to, template_key, body, attachments=None, subject=None):
        message = EmailMessage(subject or 'Mrs. Hosur 2027', body, settings.EMAIL_FROM, [to])
        for name, content, mime in attachments or []:
            message.attach(name, content, mime)
        message.send(fail_silently=False)
        return SendResult(True, f'console-email-{uuid.uuid4().hex[:12]}')


class ConsoleSms:
    channel = 'sms'

    def send(self, to, template_key, body, attachments=None):
        logger.warning('[DEV SMS] to=%s template=%s: %s', to, template_key, body)
        print(f'[DEV SMS] to={to} template={template_key}: {body}', flush=True)
        return SendResult(True, f'console-sms-{uuid.uuid4().hex[:12]}')


def get_provider(channel):
    if channel == 'whatsapp':
        if settings.WHATSAPP_PROVIDER == 'mock':
            return MockWhatsApp()
    elif channel == 'email':
        if settings.EMAIL_PROVIDER == 'console':
            return ConsoleEmail()
    elif channel == 'sms':
        if settings.SMS_PROVIDER == 'console':
            return ConsoleSms()
    raise NotImplementedError(f'No provider configured for channel {channel!r} (external integration pending)')
