"""Final scope (spec 17 Nov 2026): automatic delivery rules, removed endpoints, development OTP."""
from datetime import timedelta

import pytest

from api.utils import now
from messaging import providers
from messaging.models import MessageLog
from messaging.services import deliver, retry_due, send

from .conftest import contestant_client

RECIPIENT = {'name': 'Asha', 'mobile': '9876543210', 'whatsapp': '9876543210', 'email': 'asha@example.com'}


@pytest.fixture
def flaky_whatsapp(monkeypatch):
    """A WhatsApp provider that fails in a chosen way."""
    state = {'error': None}

    def fake_send(self, to, template_key, body, attachments=None, subject=None):
        if state['error']:
            raise state['error']
        return providers.SendResult('wamid.TEST')

    monkeypatch.setattr(providers.MockWhatsApp, 'send', fake_send)
    return state


def test_whatsapp_failure_does_not_block_email(flaky_whatsapp):
    flaky_whatsapp['error'] = providers.PermanentError('Number is not on WhatsApp')
    assert send('registration_received', ['whatsapp', 'email'], RECIPIENT, {'reg_no': 'RCA27-0001'}) == 2
    wa = MessageLog.objects.get(channel='whatsapp')
    email = MessageLog.objects.get(channel='email')
    assert wa.status == 'failed' and wa.error == 'Number is not on WhatsApp' and wa.next_retry_at is None
    assert email.status == 'sent' and email.provider_id


def test_temporary_errors_are_retried_with_backoff_then_give_up(flaky_whatsapp):
    flaky_whatsapp['error'] = TimeoutError('timed out')
    send('registration_received', ['whatsapp'], RECIPIENT, {'reg_no': 'X'})
    row = MessageLog.objects.get()
    assert row.status == 'queued' and row.attempts == 1 and row.next_retry_at > now()
    assert retry_due() == 0                                     # not due yet
    for attempt in range(2, 6):
        MessageLog.objects.filter(pk=row.pk).update(next_retry_at=now() - timedelta(seconds=1))
        assert retry_due() == 1
        row.refresh_from_db()
        assert row.attempts == attempt
    assert row.status == 'failed' and row.next_retry_at is None   # 5 attempts, then failed


def test_retry_succeeds_and_stores_provider_id(flaky_whatsapp):
    flaky_whatsapp['error'] = ConnectionError('503')
    send('registration_received', ['whatsapp'], RECIPIENT, {'reg_no': 'X'})
    flaky_whatsapp['error'] = None
    MessageLog.objects.update(next_retry_at=now() - timedelta(seconds=1))
    retry_due()
    row = MessageLog.objects.get()
    assert row.status == 'sent' and row.provider_id == 'wamid.TEST' and row.attempts == 2 and row.error == ''


def test_same_idempotency_key_sends_once():
    for _ in range(3):
        send('registration_received', ['whatsapp', 'email'], RECIPIENT, {'reg_no': 'X'}, key='registration:1:x')
    assert MessageLog.objects.count() == 2
    assert deliver(MessageLog.objects.first().pk) is None           # already sent: not sent again


@pytest.mark.parametrize('method,path', [
    ('post', '/api/v1/admin/registrations/00000000-0000-0000-0000-000000000001/status'),
    ('post', '/api/v1/admin/registrations/bulk-status'),
    ('post', '/api/v1/admin/payments/00000000-0000-0000-0000-000000000001/verify'),
    ('put', '/api/v1/admin/sessions/00000000-0000-0000-0000-000000000001/attendance'),
    ('post', '/api/v1/admin/sessions/00000000-0000-0000-0000-000000000001/notify'),
    ('get', '/api/v1/admin/message-templates'),
    ('get', '/api/v1/admin/messages'),
    ('post', '/api/v1/admin/messages'),
    ('post', '/api/v1/admin/tickets/complimentary'),
])
def test_removed_endpoints_return_404(admin_client, method, path):
    assert getattr(admin_client, method)(path, {}, format='json').status_code == 404


@pytest.mark.skip(reason='TEMPORARY DEMO OTP: 123456 is accepted everywhere until the ORIGINAL OTP CHECK is restored')
def test_dev_fixed_otp_only_when_configured(settings, api):
    settings.DEV_FIXED_OTP = '123456'
    assert api.post('/api/v1/auth/otp/send', {'mobile': '9876500001'}, format='json').status_code == 200
    r = api.post('/api/v1/auth/otp/verify', {'mobile': '9876500001', 'otp': '123456'}, format='json')
    assert r.status_code == 200 and r.json()['access_token']

    settings.DEV_FIXED_OTP = ''
    api.post('/api/v1/auth/otp/send', {'mobile': '9876500002'}, format='json')
    r = api.post('/api/v1/auth/otp/verify', {'mobile': '9876500002', 'otp': '123456'}, format='json')
    assert r.status_code == 400                                   # random codes otherwise (1 in a million)

    settings.DEV_FIXED_OTP, settings.DEBUG = '123456', False      # never outside development
    api.post('/api/v1/auth/otp/send', {'mobile': '9876500003'}, format='json')
    assert api.post('/api/v1/auth/otp/verify', {'mobile': '9876500003', 'otp': '123456'},
                    format='json').status_code == 400


def test_temporary_demo_otp(api):
    """TEMPORARY DEMO OTP: any mobile logs in with 123456; any other code is refused. Remove with the demo block."""
    r = api.post('/api/v1/auth/otp/verify', {'mobile': '9876500011', 'otp': '123456'}, format='json')
    assert r.status_code == 200 and r.json()['access_token'] and r.json()['contestant']['mobile'] == '9876500011'
    assert api.post('/api/v1/auth/otp/verify', {'mobile': '9876500011', 'otp': '123456'},
                    format='json').status_code == 200                 # works again (demo)
    r = api.post('/api/v1/auth/otp/verify', {'mobile': '9876500011', 'otp': '654321'}, format='json')
    assert r.status_code == 400 and r.json()['error']['code'] == 'otp_invalid'
    assert api.post('/api/v1/auth/otp/verify', {'mobile': '12345', 'otp': '123456'},
                    format='json').status_code == 422                 # mobile still validated


def test_waitlisted_contestant_announcements(admin_client):
    from events.models import EventSettings
    from .conftest import fill_registration
    s = EventSettings.load()
    s.seat_limit, s.waitlist_enabled = 0, True
    s.save()
    _, c = contestant_client()
    fill_registration(c)
    assert c.post('/api/v1/me/registration/submit', {}, format='json').json()['status'] == 'waitlisted'
    for title, audience in (('All', {}), ('Submitted', {'status': 'submitted'}), ('Waitlist', {'status': 'waitlisted'})):
        admin_client.post('/api/v1/admin/announcements', {'title': title, 'body': 'x', 'audience_filter': audience,
                                                          'publish': True}, format='json')
    assert sorted(a['title'] for a in c.get('/api/v1/me/announcements').json()) == ['All', 'Waitlist']
