"""Message providers.

Development uses mocks only (no external calls):
  * WhatsApp  -> MockWhatsApp: logs the message (and the attached PDF's name) and returns a fake id.
  * Email     -> Django mail backend (console in development), PDF attached.
  * SMS       -> ConsoleSms: prints to the server log (OTP codes appear here in development).

The real providers (Meta WhatsApp Cloud API or a BSP, an email service, an SMS provider) are added
behind the same `send()` signature once their accounts exist (spec 14 D4).

Providers raise `PermanentError` for problems a retry cannot fix (number not on WhatsApp, invalid
email, template rejected). Any other exception is treated as temporary and retried.
"""

import logging
import uuid
from dataclasses import dataclass

from django.conf import settings
from django.core.mail import EmailMessage

logger = logging.getLogger('mrs_hosur')


class PermanentError(Exception):
    """Delivery can never succeed; do not retry."""


class TemporaryError(Exception):
    """Timeout, 5xx, rate limit: retry later."""


@dataclass
class SendResult:
    provider_id: str = ''


class MockWhatsApp:
    channel = 'whatsapp'

    def send(self, to, template_key, body, attachments=None, subject=None):
        names = ', '.join(name for name, _, _ in attachments or []) or 'none'
        provider_id = f'mock-wa-{uuid.uuid4().hex[:16]}'
        logger.info('[MOCK WHATSAPP] to=+91%s template=%s document=%s id=%s\n%s',
                    to, template_key, names, provider_id, body)
        return SendResult(provider_id)


class DjangoEmail:
    channel = 'email'

    def send(self, to, template_key, body, attachments=None, subject=None):
        message = EmailMessage(subject or 'Mrs. Hosur 2027', body, settings.EMAIL_FROM, [to])
        for name, content, mime in attachments or []:
            message.attach(name, content, mime)
        message.send(fail_silently=False)
        return SendResult(f'email-{uuid.uuid4().hex[:12]}')


class ConsoleSms:
    channel = 'sms'

    def send(self, to, template_key, body, attachments=None, subject=None):
        logger.warning('[DEV SMS] to=%s template=%s: %s', to, template_key, body)
        print(f'[DEV SMS] to={to} template={template_key}: {body}', flush=True)
        return SendResult(f'console-sms-{uuid.uuid4().hex[:12]}')


def get_provider(channel):
    if channel == 'whatsapp' and settings.WHATSAPP_PROVIDER == 'mock':
        return MockWhatsApp()
    if channel == 'email' and settings.EMAIL_PROVIDER == 'console':
        return DjangoEmail()
    if channel == 'sms' and settings.SMS_PROVIDER == 'console':
        return ConsoleSms()
    raise NotImplementedError(f'No provider configured for channel {channel!r} (external integration pending)')
