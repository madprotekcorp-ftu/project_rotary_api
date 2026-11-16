import io

from django.core import mail
from PIL import Image

from api import storage
from events.models import EventSettings
from messaging.models import MessageLog
from payments.models import Payment
from registrations.models import Registration, RegistrationFile

from .conftest import contestant_client, fill_registration, jpeg_bytes, pay_with_mock_bank, set_deadline, upload


def test_full_online_registration_and_payment(admin_client):
    contestant, c = contestant_client()
    fill_registration(c)
    r = c.post('/api/v1/me/registration/submit', {'payment_mode': 'online'}, format='json')
    assert r.status_code == 200, r.content
    reg = r.json()
    assert reg['status'] == 'submitted' and reg['reg_no'] == 'RCA27-0001' and reg['payment_status'] == 'unpaid'
    assert MessageLog.objects.filter(template_key='registration_received').exists()

    # Pay: the order is reused when Pay is clicked twice.
    first = c.post('/api/v1/payments/orders', format='json').json()
    again = c.post('/api/v1/payments/orders', format='json').json()
    assert first['order_id'] == again['order_id'] and first['amount_paise'] == 999900 and 'redirect_url' in first
    assert Payment.objects.count() == 1

    from rest_framework.test import APIClient
    assert APIClient().post(f"/api/v1/payments/mock/{first['order_id']}", {'outcome': 'success'}).status_code == 302
    status = c.get(f"/api/v1/payments/orders/{first['order_id']}").json()
    assert status == {'status': 'success', 'reg_no': 'RCA27-0001'}
    assert c.get('/api/v1/me/registration').json()['payment_status'] == 'success'   # updated in the same transaction

    receipt = c.get('/api/v1/me/receipt.pdf')
    assert receipt.status_code == 200 and receipt['Content-Type'] == 'application/pdf'
    assert receipt.content.startswith(b'%PDF')
    assert c.post('/api/v1/payments/orders', format='json').status_code == 409          # already paid
    assert MessageLog.objects.filter(template_key='payment_success').count() == 2       # whatsapp + email
    assert len(mail.outbox) >= 1


def test_duplicate_callback_has_no_extra_effect():
    _, c = contestant_client()
    fill_registration(c)
    c.post('/api/v1/me/registration/submit', {'payment_mode': 'online'}, format='json')
    order_id = pay_with_mock_bank(c)
    from payments.gateways import mock_signature
    payment = Payment.objects.get(order_id=order_id)
    payload = {'order_id': order_id, 'status': 'success', 'amount_paise': payment.amount_paise,
               'bank_txn_id': payment.gateway_data['bank_txn_id']}
    payload['signature'] = mock_signature(payload)
    from rest_framework.test import APIClient
    for _ in range(3):
        assert APIClient().post('/api/v1/payments/callback/mock', payload, format='json').status_code == 200
    assert MessageLog.objects.filter(template_key='payment_success').count() == 2
    payload['signature'] = 'bad'
    assert APIClient().post('/api/v1/payments/callback/mock', payload, format='json').status_code == 403


def test_failed_payment_then_retry_creates_new_order():
    _, c = contestant_client()
    fill_registration(c)
    c.post('/api/v1/me/registration/submit', {'payment_mode': 'online'}, format='json')
    failed = pay_with_mock_bank(c, 'failed')
    assert c.get(f'/api/v1/payments/orders/{failed}').json()['status'] == 'failed'
    assert c.get('/api/v1/me/registration').json()['payment_status'] == 'failed'
    second = pay_with_mock_bank(c, 'success')
    assert second != failed
    assert c.get('/api/v1/me/registration').json()['payment_status'] == 'success'


def test_submit_rules_in_spec_order():
    _, c = contestant_client('9000000001')
    fill_registration(c, email='one@example.com', married=False)
    r = c.post('/api/v1/me/registration/submit', {'payment_mode': 'online'}, format='json')
    assert r.status_code == 409 and r.json()['error']['code'] == 'not_eligible'

    _, c2 = contestant_client('9000000002')
    fill_registration(c2, email='same@example.com')
    assert c2.post('/api/v1/me/registration/submit', {'payment_mode': 'online'}, format='json').status_code == 200
    _, c3 = contestant_client('9000000003')
    fill_registration(c3, email='SAME@example.com')
    r = c3.post('/api/v1/me/registration/submit', {'payment_mode': 'online'}, format='json')
    assert r.status_code == 409 and r.json()['error']['code'] == 'duplicate_email'

    set_deadline(-1)
    r = c3.post('/api/v1/me/registration/submit', {'payment_mode': 'online'}, format='json')
    assert r.status_code == 409 and r.json()['error']['code'] == 'registration_closed'
    r = c3.patch('/api/v1/me/registration', {'city': 'Bengaluru'}, format='json')
    assert r.status_code == 409


def test_missing_fields_are_listed_at_submit():
    _, c = contestant_client()
    c.get('/api/v1/me/registration')
    r = c.post('/api/v1/me/registration/submit', {'payment_mode': 'online'}, format='json')
    assert r.status_code == 422
    fields = r.json()['error']['fields']
    for name in ('full_name', 'dob', 'intro', 'photos', 'id_proof', 'decl_terms'):
        assert name in fields


def test_seats_full_and_waitlist():
    s = EventSettings.load()
    s.seat_limit = 1
    s.save()
    _, c1 = contestant_client('9000000011')
    fill_registration(c1, email='a1@example.com')
    for _ in range(1):
        c1.post('/api/v1/me/registration/files', {'kind': 'payment_ack', 'file': upload('ack.jpg')}, format='multipart')
    r = c1.post('/api/v1/me/registration/submit', {'payment_mode': 'offline'}, format='json')
    assert r.json()['payment_status'] == 'offline_pending'          # offline pending holds a seat (spec)

    _, c2 = contestant_client('9000000012')
    fill_registration(c2, email='a2@example.com')
    r = c2.post('/api/v1/me/registration/submit', {'payment_mode': 'online'}, format='json')
    assert r.status_code == 409 and r.json()['error']['code'] == 'seats_full'

    EventSettings.objects.filter(pk=s.pk).update(waitlist_enabled=True)
    r = c2.post('/api/v1/me/registration/submit', {'payment_mode': 'online'}, format='json')
    assert r.status_code == 200 and r.json()['status'] == 'waitlisted' and r.json()['reg_no'] == 'RCA27-0002'
    assert c2.post('/api/v1/payments/orders', format='json').status_code == 409       # waitlisted: no payment


def test_offline_payment_verification(admin_client):
    _, c = contestant_client()
    fill_registration(c)
    r = c.post('/api/v1/me/registration/submit', {'payment_mode': 'offline'}, format='json')
    assert r.status_code == 422 and 'payment_ack' in r.json()['error']['fields']
    c.post('/api/v1/me/registration/files', {'kind': 'payment_ack', 'file': upload('ack.pdf', b'%PDF-1.4 test',
                                                                                   'application/pdf')},
           format='multipart')
    assert c.post('/api/v1/me/registration/submit', {'payment_mode': 'offline'}, format='json').status_code == 200
    queue = admin_client.get('/api/v1/admin/payments?mode=offline&status=pending').json()
    assert queue['total'] == 1 and queue['items'][0]['ack_files'][0]['mime'] == 'application/pdf'
    pid = queue['items'][0]['id']
    r = admin_client.post(f'/api/v1/admin/payments/{pid}/verify', {'approved': False, 'note': ''}, format='json')
    assert r.status_code == 422
    r = admin_client.post(f'/api/v1/admin/payments/{pid}/verify', {'approved': True, 'note': 'OK'}, format='json')
    assert r.status_code == 200 and r.json()['status'] == 'success' and r.json()['verified_by'] == 'Super_Admin'
    assert c.get('/api/v1/me/registration').json()['payment_status'] == 'success'

    r = admin_client.post(f'/api/v1/admin/payments/{pid}/refund', {'amount_paise': 999900, 'reason': 'Withdrew'},
                          format='json')
    assert r.status_code == 200 and r.json()['status'] == 'refunded'
    assert c.get('/api/v1/me/registration').json()['payment_status'] == 'refunded'


def test_uploads_are_checked_and_cleaned():
    _, c = contestant_client()
    c.get('/api/v1/me/registration')
    r = c.post('/api/v1/me/registration/files', {'kind': 'photo', 'file': upload('evil.jpg', b'MZ\x90\x00 not an image')},
               format='multipart')
    assert r.status_code == 422 and 'file' in r.json()['error']['fields']
    r = c.post('/api/v1/me/registration/files', {'kind': 'photo', 'file': upload('p.jpg', jpeg_bytes(with_exif=True))},
               format='multipart')
    assert r.status_code == 201
    row = RegistrationFile.objects.get(pk=r.json()['id'])
    stored = Image.open(io.BytesIO(storage.read_private(row.storage_key)))
    assert max(stored.size) <= 2000 and not stored.getexif()           # resized and EXIF removed
    for _ in range(4):
        c.post('/api/v1/me/registration/files', {'kind': 'photo', 'file': upload()}, format='multipart')
    r = c.post('/api/v1/me/registration/files', {'kind': 'photo', 'file': upload()}, format='multipart')
    assert r.status_code == 422                                          # 6th photo refused
    url = c.get('/api/v1/me/registration').json()['photos'][0]['url']
    from rest_framework.test import APIClient
    path = url.split('://', 1)[1].split('/', 1)[1]
    assert APIClient().get('/' + path).status_code == 200                # signed URL works
    assert APIClient().get('/' + path[:-3] + 'xyz').status_code == 404  # tampered token fails


def test_contestants_cannot_see_each_other(admin_client):
    owner, c = contestant_client('9000000021')
    fill_registration(c, email='owner@example.com')
    c.post('/api/v1/me/registration/submit', {'payment_mode': 'online'}, format='json')
    order_id = c.post('/api/v1/payments/orders', format='json').json()['order_id']
    file_id = RegistrationFile.objects.filter(registration__contestant=owner).first().id
    _, other = contestant_client('9000000022')
    assert other.get(f'/api/v1/payments/orders/{order_id}').status_code == 404
    other.get('/api/v1/me/registration')
    assert other.delete(f'/api/v1/me/registration/files/{file_id}').status_code == 404


def test_needs_changes_resubmission_keeps_reg_no_and_payment(admin_client):
    _, c = contestant_client()
    fill_registration(c)
    reg = c.post('/api/v1/me/registration/submit', {'payment_mode': 'online'}, format='json').json()
    pay_with_mock_bank(c)
    r = admin_client.post(f"/api/v1/admin/registrations/{reg['id']}/status",
                          {'status': 'needs_changes', 'note': ''}, format='json')
    assert r.status_code == 422
    r = admin_client.post(f"/api/v1/admin/registrations/{reg['id']}/status",
                          {'status': 'needs_changes', 'note': 'Please add a clearer photo'}, format='json')
    assert r.status_code == 200 and r.json()['admin_note'] == 'Please add a clearer photo'
    assert c.patch('/api/v1/me/registration', {'city': 'Krishnagiri'}, format='json').status_code == 200
    r = c.post('/api/v1/me/registration/submit', {'payment_mode': 'online'}, format='json')
    body = r.json()
    assert body['status'] == 'submitted' and body['reg_no'] == reg['reg_no']
    assert body['payment_status'] == 'success' and body['admin_note'] is None
    assert Registration.objects.get(pk=reg['id']).history.count() == 3   # submit, needs_changes, resubmit
