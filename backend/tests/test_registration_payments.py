import io
import time

from django.core import mail, signing
from PIL import Image
from rest_framework.test import APIClient

from api import storage
from events.models import EventSettings
from messaging.models import MessageLog
from payments.models import GatewayCallback, Payment, Refund
from registrations.models import Registration, RegistrationFile

from .conftest import contestant_client, fill_registration, jpeg_bytes, pay_with_mock_bank, set_deadline, upload


def submit(client):
    return client.post('/api/v1/me/registration/submit', {}, format='json')


def test_full_online_registration_and_payment(admin_client):
    contestant, c = contestant_client()
    fill_registration(c)
    r = submit(c)
    assert r.status_code == 200, r.content
    reg = r.json()
    assert reg['status'] == 'submitted' and reg['reg_no'] == 'RCA27-0001' and reg['payment_status'] == 'pending'
    assert 'payment_mode' not in reg and 'admin_note' not in reg and 'payment_ack' not in reg
    assert submit(c).json()['reg_no'] == 'RCA27-0001'                      # idempotent
    assert c.get('/api/v1/me/epass.pdf').status_code == 403                 # no e-pass before payment

    # Pay: the order is reused when Pay is clicked twice.
    first = c.post('/api/v1/payments/orders', format='json').json()
    again = c.post('/api/v1/payments/orders', format='json').json()
    assert first['order_id'] == again['order_id'] and first['amount_paise'] == 999900 and 'redirect_url' in first
    assert Payment.objects.count() == 1

    assert APIClient().post(f"/api/v1/payments/mock/{first['order_id']}", {'outcome': 'success'}).status_code == 302
    status = c.get(f"/api/v1/payments/orders/{first['order_id']}").json()
    assert status == {'status': 'success', 'reg_no': 'RCA27-0001'}
    assert c.get('/api/v1/me/registration').json()['payment_status'] == 'success'   # same transaction

    # Spec 5.3 / 6.1: e-pass issued on payment, sent once on WhatsApp and email with the PDF.
    reg_row = Registration.objects.get()
    assert reg_row.qr_token and len(reg_row.qr_token) >= 24 and reg_row.pass_delivery_queued_at
    passes = MessageLog.objects.filter(template_key='finale_pass')
    assert sorted(passes.values_list('channel', flat=True)) == ['email', 'whatsapp']
    assert all(m.status == 'sent' and m.attachment == 'epass' for m in passes)
    email = [m for m in mail.outbox if 'e-pass' in m.subject][0]
    assert email.attachments[0][0] == 'e-pass-RCA27-0001.pdf' and email.attachments[0][1].startswith(b'%PDF')
    assert c.get('/api/v1/me/epass.pdf').content.startswith(b'%PDF')

    receipt = c.get('/api/v1/me/receipt.pdf')
    assert receipt.status_code == 200 and receipt.content.startswith(b'%PDF')
    r = c.post('/api/v1/payments/orders', format='json')
    assert r.status_code == 409 and r.json()['error']['code'] == 'payment_failed'
    assert r.json()['error']['message'] == 'Already paid'


def test_duplicate_callback_sends_one_epass_per_channel():
    _, c = contestant_client()
    fill_registration(c)
    submit(c)
    order_id = pay_with_mock_bank(c)
    from payments.gateways import mock_signature
    payment = Payment.objects.get(order_id=order_id)
    payload = {'order_id': order_id, 'status': 'success', 'amount_paise': payment.amount_paise,
               'bank_txn_id': payment.gateway_data['bank_txn_id']}
    payload['signature'] = mock_signature(payload)
    for _ in range(3):
        assert APIClient().post('/api/v1/payments/callback/mock', payload, format='json').status_code == 200
    assert MessageLog.objects.filter(template_key='finale_pass').count() == 2
    payload['signature'] = 'bad'
    assert APIClient().post('/api/v1/payments/callback/mock', payload, format='json').status_code == 403
    assert GatewayCallback.objects.filter(signature_valid=False).count() == 1   # every callback is stored


def test_failed_payment_then_retry_creates_new_order():
    _, c = contestant_client()
    fill_registration(c)
    submit(c)
    failed = pay_with_mock_bank(c, 'failed')
    assert c.get(f'/api/v1/payments/orders/{failed}').json()['status'] == 'failed'
    assert c.get('/api/v1/me/registration').json()['payment_status'] == 'failed'
    second = pay_with_mock_bank(c, 'success')
    assert second != failed
    assert c.get('/api/v1/me/registration').json()['payment_status'] == 'success'


def test_payment_order_needs_a_submitted_registration():
    _, c = contestant_client()
    c.get('/api/v1/me/registration')
    r = c.post('/api/v1/payments/orders', format='json')
    assert r.status_code == 409 and r.json()['error']['code'] == 'payment_failed'


def test_submit_rules_in_spec_order():
    _, c = contestant_client('9000000001')
    fill_registration(c, email='one@example.com', married=False)
    r = submit(c)
    assert r.status_code == 409 and r.json()['error']['code'] == 'not_eligible'

    _, c2 = contestant_client('9000000002')
    fill_registration(c2, email='same@example.com')
    assert submit(c2).status_code == 200
    _, c3 = contestant_client('9000000003')
    fill_registration(c3, email='SAME@example.com')
    r = submit(c3)
    assert r.status_code == 409 and r.json()['error']['code'] == 'duplicate_email'

    set_deadline(-1)
    r = submit(c3)
    assert r.status_code == 409 and r.json()['error']['code'] == 'registration_closed'
    r = c3.patch('/api/v1/me/registration', {'city': 'Bengaluru'}, format='json')
    assert r.status_code == 409
    # A submitted registration can no longer be edited.
    r = c2.patch('/api/v1/me/registration', {'city': 'Bengaluru'}, format='json')
    assert r.status_code == 403 and r.json()['error']['code'] == 'forbidden'


def test_missing_fields_are_listed_at_submit():
    _, c = contestant_client()
    c.get('/api/v1/me/registration')
    r = submit(c)
    assert r.status_code == 422
    fields = r.json()['error']['fields']
    for name in ('full_name', 'dob', 'intro', 'photos', 'id_proof', 'decl_terms'):
        assert name in fields


def test_seats_are_taken_by_paid_registrations_only_and_waitlist():
    s = EventSettings.load()
    s.seat_limit = 1
    s.save()
    _, c1 = contestant_client('9000000011')
    fill_registration(c1, email='a1@example.com')
    assert submit(c1).json()['payment_status'] == 'pending'
    _, c2 = contestant_client('9000000012')
    fill_registration(c2, email='a2@example.com')
    assert submit(c2).json()['status'] == 'submitted'          # an unpaid registration does not hold the seat

    pay_with_mock_bank(c1)                                     # c1 takes the only seat
    r = c2.post('/api/v1/payments/orders', format='json')      # re-checked when the order is created
    assert r.status_code == 409 and r.json()['error']['code'] == 'seats_full'

    _, c3 = contestant_client('9000000013')
    fill_registration(c3, email='a3@example.com')
    r = submit(c3)
    assert r.status_code == 409 and r.json()['error']['code'] == 'seats_full'
    EventSettings.objects.filter(pk=s.pk).update(waitlist_enabled=True)
    r = submit(c3)
    assert r.status_code == 200 and r.json()['status'] == 'waitlisted' and r.json()['reg_no'] == 'RCA27-0003'
    assert r.json()['payment_status'] == 'unpaid'
    assert c3.post('/api/v1/payments/orders', format='json').json()['error']['code'] == 'payment_failed'


def test_full_refund_invalidates_epass_and_promotes_waitlist(admin_client):
    s = EventSettings.load()
    s.seat_limit, s.waitlist_enabled = 1, True
    s.save()
    _, c1 = contestant_client('9000000031')
    fill_registration(c1, email='b1@example.com')
    reg1 = submit(c1).json()
    pay_with_mock_bank(c1)
    _, c2 = contestant_client('9000000032')
    fill_registration(c2, email='b2@example.com')
    assert submit(c2).json()['status'] == 'waitlisted'

    pid = admin_client.get('/api/v1/admin/payments?status=success').json()['items'][0]['id']
    r = admin_client.post(f'/api/v1/admin/payments/{pid}/refund', {'amount_paise': 0, 'reason': 'x'}, format='json')
    assert r.status_code == 422 and 'amount_paise' in r.json()['error']['fields']
    r = admin_client.post(f'/api/v1/admin/payments/{pid}/refund', {'amount_paise': 100000, 'reason': ''}, format='json')
    assert r.status_code == 422 and 'reason' in r.json()['error']['fields']
    r = admin_client.post(f'/api/v1/admin/payments/{pid}/refund', {'amount_paise': 100000, 'reason': 'Partial'},
                          format='json')
    assert r.status_code == 200 and r.json()['refunded_paise'] == 100000 and r.json()['status'] == 'success'
    r = admin_client.post(f'/api/v1/admin/payments/{pid}/refund', {'amount_paise': 899900, 'reason': 'Withdrew'},
                          format='json')
    assert r.status_code == 200 and r.json()['status'] == 'refunded'
    assert Refund.objects.filter(status='completed').count() == 2
    assert c1.get('/api/v1/me/registration').json()['payment_status'] == 'refunded'
    assert c1.get('/api/v1/me/epass.pdf').status_code == 403
    token = Registration.objects.get(pk=reg1['id']).qr_token
    r = admin_client.post('/api/v1/admin/checkin/scan', {'qr_token': token}, format='json')
    assert r.status_code == 409 and 'payment not confirmed' in r.json()['error']['message']
    assert admin_client.get('/api/v1/admin/stats').json()['contestant_revenue_paise'] == 0
    # The seat freed up: the waitlisted contestant may now pay.
    promoted = c2.get('/api/v1/me/registration').json()
    assert promoted['status'] == 'submitted' and promoted['payment_status'] == 'pending'
    assert c2.post('/api/v1/payments/orders', format='json').status_code == 200


def test_uploads_are_checked_and_cleaned():
    _, c = contestant_client()
    c.get('/api/v1/me/registration')
    r = c.post('/api/v1/me/registration/files', {'kind': 'payment_ack', 'file': upload()}, format='multipart')
    assert r.status_code == 422 and 'kind' in r.json()['error']['fields']     # offline payment removed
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
    path = url.split('://', 1)[1].split('/', 1)[1]
    assert APIClient().get('/' + path).status_code == 200                # signed URL works
    assert APIClient().get('/' + path[:-3] + 'xyz').status_code == 404  # tampered token fails


def test_photo_links_last_24_hours_documents_10_minutes():
    _, c = contestant_client()
    fill_registration(c)
    body = c.get('/api/v1/me/registration').json()

    def lifetime(url):
        token = url.rsplit('/', 1)[1]
        return signing.loads(token, salt='mrs-hosur.private-file')['e'] - int(time.time())

    assert lifetime(body['photos'][0]['url']) > 23 * 3600
    assert lifetime(body['id_proof']['url']) <= 600


def test_contestants_cannot_see_each_other(admin_client):
    owner, c = contestant_client('9000000021')
    fill_registration(c, email='owner@example.com')
    submit(c)
    order_id = c.post('/api/v1/payments/orders', format='json').json()['order_id']
    file_id = RegistrationFile.objects.filter(registration__contestant=owner).first().id
    _, other = contestant_client('9000000022')
    assert other.get(f'/api/v1/payments/orders/{order_id}').status_code == 404
    other.get('/api/v1/me/registration')
    assert other.delete(f'/api/v1/me/registration/files/{file_id}').status_code == 404
