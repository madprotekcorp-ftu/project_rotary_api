"""Omniware adapter tests. The bank is replaced by a fake that answers like the real test kit did
(17 Nov 2026), so these tests never touch the network."""
import hashlib
import urllib.parse
from datetime import timedelta

import pytest
from rest_framework.test import APIClient

from accounts.models import SubjectType
from api.utils import now
from messaging.models import MessageLog
from payments import omniware
from payments.models import Payment, Refund
from registrations.models import Registration

from .conftest import contestant_client, fill_registration, make_admin, client_for

SALT = 'test-salt-123'
LINK = 'https://pgbiz.omniware.in/v2/executepaymentrequesturl/test-uuid'


class FakeOmniware:
    """Scripted stand-in for Omniware's HTTP API."""

    def __init__(self):
        self.calls = []
        self.status_rows = None          # None -> "Transaction not found"
        self.status_error = None
        self.refund_error = None
        self.refunds = []                # what /v2/refundstatus reports
        self.refund_state = 'Refund Initiated'

    def __call__(self, path, params):
        self.calls.append((path, dict(params)))
        if path == '/v2/getpaymentrequesturl':
            return {'data': {'url': LINK, 'uuid': 'test-uuid', 'order_id': params['order_id']}}
        if path == '/v2/paymentstatus':
            if self.status_error:
                return {'error': {'code': self.status_error, 'message': 'x'}}
            if self.status_rows is None:
                return {'error': {'code': 1028, 'message': 'Transaction not found'}}
            return {'data': self.status_rows, 'hash': 'IGNORED'}
        if path == '/v2/refundrequest':
            if self.refund_error:
                return {'error': {'code': self.refund_error, 'message': 'The refund amount is greater than transaction amount'}}
            self.refunds.append({'refund_id': 4351 + len(self.refunds), 'refund_amount': params['amount'],
                                 'merchant_refund_id': params['merchant_refund_id']})
            return {'data': {'transaction_id': params['transaction_id'], 'refund_id': self.refunds[-1]['refund_id'],
                             'merchant_refund_id': params['merchant_refund_id']}}
        if path == '/v2/refundstatus':        # the real API returns `data` as a list
            return {'data': [{'transaction_id': params['transaction_id'], 'refund_details': [
                {**r, 'refund_status': self.refund_state} for r in self.refunds]}], 'hash': 'IGNORED'}
        raise AssertionError(path)

    def last(self, path):
        return [p for c, p in self.calls if c == path][-1]


@pytest.fixture
def bank(settings, monkeypatch):
    settings.PAYMENT_GATEWAY = 'omniware'
    settings.OMNIWARE_BASE_URL = 'https://pgbiz.example'
    settings.OMNIWARE_API_KEY = 'test-api-key'
    settings.OMNIWARE_SALT = SALT
    settings.OMNIWARE_MODE = 'TEST'
    settings.OMNIWARE_LINK_MINUTES = 15
    settings.SITE_URL = 'http://localhost:5173'
    settings.API_PUBLIC_URL = 'http://127.0.0.1:8000'
    fake = FakeOmniware()
    monkeypatch.setattr(omniware.OmniwareGateway, '_post', fake)
    return fake


def bank_return_fields(order_id, code=0, amount='9999.00', txn='TGDEMNA32405F17E1'):
    """Form fields as Omniware sent them on the real test kit (blank fields included)."""
    fields = {
        'order_id': order_id, 'amount': amount, 'currency': 'INR', 'description': 'Mrs. Hosur 2027 registration fee',
        'name': 'Asha Kumar', 'email': 'asha@example.com', 'phone': '9876543210', 'address_line_1': '',
        'address_line_2': '', 'city': 'Hosur', 'state': '', 'country': 'IND', 'zip_code': '635109',
        'udf1': 'registration', 'udf2': '', 'udf3': '', 'udf4': '', 'udf5': '', 'transaction_id': txn,
        'payment_mode': 'Netbanking', 'payment_channel': 'Demo Bank', 'payment_datetime': '2026-11-17 13:26:59',
        'response_code': str(code), 'response_message': 'Transaction successful' if code == 0 else 'Transaction failed',
        'error_desc': '' if code == 0 else 'Transaction failed', 'cardmasked': '', 'bank_ref_id': '',
        'amount_orig': amount, 'tdr_amount': '0', 'tax_on_tdr_amount': '0',
    }
    fields['hash'] = omniware.make_hash(fields, SALT)
    return fields


def post_form(path, fields):
    return APIClient().generic('POST', path, urllib.parse.urlencode(fields),
                               content_type='application/x-www-form-urlencoded')


def submitted_contestant(mobile='9876543210'):
    contestant, c = contestant_client(mobile)
    fill_registration(c)
    assert c.post('/api/v1/me/registration/submit', {}, format='json').status_code == 200
    return contestant, c


def success_row(order_id, amount='9999.00', txn='TGDEMNA32405F17E1'):
    return [{'transaction_id': txn, 'response_code': 0, 'response_message': 'SUCCESS',
             'authorization_staus': 'captured', 'order_id': order_id, 'amount': amount, 'amount_orig': amount}]


# ---------------------------------------------------------------- pure helpers

def test_hash_matches_the_guide_algorithm():
    params = {'b': ' two ', 'a': 'one', 'c': '', 'd': None}
    expected = hashlib.sha512(b'SALT|one|two').hexdigest().upper()      # sorted keys, blanks skipped, trimmed
    assert omniware.make_hash(params, 'SALT') == expected


def test_money_conversion_is_exact():
    assert omniware.to_rupees(999900) == '9999.00' and omniware.to_rupees(5) == '0.05'
    assert omniware.to_paise('9999.00') == 999900 and omniware.to_paise('10.5') == 1050
    assert omniware.to_paise('1.005') is None and omniware.to_paise('abc') is None


def test_response_codes():
    assert omniware.map_code('0') == 'success' and omniware.map_code(0) == 'success'
    assert omniware.map_code(1000) == 'failed' and omniware.map_code('1043') == 'failed'
    assert omniware.map_code(1006) == 'pending' and omniware.map_code(1028) == 'pending'


# ---------------------------------------------------------------- full flows

def test_order_link_and_successful_browser_return(bank):
    _, c = submitted_contestant()
    r = c.post('/api/v1/payments/orders', format='json')
    assert r.status_code == 200, r.content
    body = r.json()
    assert body['redirect_url'] == LINK and body['amount_paise'] == 999900
    sent = bank.last('/v2/getpaymentrequesturl')
    assert sent['amount'] == '9999.00' and sent['mode'] == 'TEST' and sent['currency'] == 'INR'
    assert sent['return_url'] == 'http://127.0.0.1:8000/api/v1/payments/return/omniware'
    assert sent['return_url_failure'] == sent['return_url'] and sent['city'] == 'Hosur'
    assert len(sent['order_id']) <= 30 and 'hash' not in sent        # hash is added by the transport
    order_id = body['order_id']

    # Pay twice -> same order (no duplicate charge).
    assert c.post('/api/v1/payments/orders', format='json').json()['order_id'] == order_id

    bank.status_rows = success_row(order_id)
    r = post_form('/api/v1/payments/return/omniware', bank_return_fields(order_id))
    assert r.status_code == 303
    assert r['Location'] == f'http://localhost:5173/payment/return?order_id={order_id}'
    payment = Payment.objects.get(order_id=order_id)
    assert payment.status == 'success' and payment.bank_txn_id == 'TGDEMNA32405F17E1'
    assert c.get(f'/api/v1/payments/orders/{order_id}').json()['status'] == 'success'
    assert Registration.objects.get().payment_status == 'success'

    # The webhook arriving afterwards (or repeatedly) changes nothing.
    messages = MessageLog.objects.count()
    for _ in range(2):
        assert post_form('/api/v1/payments/callback/omniware', bank_return_fields(order_id)).status_code == 200
    assert MessageLog.objects.count() == messages


def test_tampered_return_is_ignored_but_customer_is_still_sent_back(bank):
    _, c = submitted_contestant()
    order_id = c.post('/api/v1/payments/orders', format='json').json()['order_id']
    fields = bank_return_fields(order_id, code=1000)
    fields['response_code'] = '0'                       # customer edits "failed" into "success"
    bank.status_rows = success_row(order_id)            # even if the status API were to say success
    r = post_form('/api/v1/payments/return/omniware', fields)
    assert r.status_code == 303 and r['Location'].endswith(f'order_id={order_id}')
    assert Payment.objects.get(order_id=order_id).status == 'pending'
    assert post_form('/api/v1/payments/callback/omniware', fields).status_code == 403
    no_hash = {k: v for k, v in fields.items() if k != 'hash'}
    assert post_form('/api/v1/payments/callback/omniware', no_hash).status_code == 403


def test_return_says_success_but_bank_not_confirmed_yet_stays_pending(bank):
    _, c = submitted_contestant()
    order_id = c.post('/api/v1/payments/orders', format='json').json()['order_id']
    bank.status_error = 1006                             # waiting for bank
    post_form('/api/v1/payments/return/omniware', bank_return_fields(order_id))
    assert Payment.objects.get(order_id=order_id).status == 'pending'
    bank.status_error = None
    bank.status_rows = success_row(order_id)
    from payments.services import recheck_pending
    Payment.objects.filter(order_id=order_id).update(created_at=now() - timedelta(minutes=11))
    assert recheck_pending() == 1
    assert Payment.objects.get(order_id=order_id).status == 'success'


def test_failed_payment(bank):
    _, c = submitted_contestant()
    order_id = c.post('/api/v1/payments/orders', format='json').json()['order_id']
    bank.status_rows = [{'transaction_id': 'TGDEMN0EA5916917B', 'response_code': 1000, 'response_message': 'FAILED',
                         'order_id': order_id, 'amount': '9999.00', 'amount_orig': '9999.00'}]
    r = post_form('/api/v1/payments/return/omniware', bank_return_fields(order_id, code=1000, txn='TGDEMN0EA5916917B'))
    assert r.status_code == 303
    assert Payment.objects.get(order_id=order_id).status == 'failed'
    assert Registration.objects.get().payment_status == 'failed'
    # Retry -> a brand-new order id (Omniware never accepts an order id twice).
    assert c.post('/api/v1/payments/orders', format='json').json()['order_id'] != order_id


def test_amount_mismatch_is_not_accepted(bank):
    _, c = submitted_contestant()
    order_id = c.post('/api/v1/payments/orders', format='json').json()['order_id']
    bank.status_rows = success_row(order_id, amount='10.00')
    post_form('/api/v1/payments/return/omniware', bank_return_fields(order_id, amount='10.00'))
    payment = Payment.objects.get(order_id=order_id)
    assert payment.status == 'pending' and 'mismatch' in payment.note


def test_expired_link_is_checked_before_a_new_order(bank):
    _, c = submitted_contestant()
    first = c.post('/api/v1/payments/orders', format='json').json()['order_id']
    payment = Payment.objects.get(order_id=first)
    payment.gateway_data = {**payment.gateway_data, 'link_expires_at': (now() - timedelta(minutes=1)).isoformat()}
    payment.save()

    bank.status_error = 1006                             # bank still deciding -> no second order yet
    r = c.post('/api/v1/payments/orders', format='json')
    assert r.status_code == 409 and r.json()['error']['code'] == 'payment_failed'

    bank.status_error = None                             # nobody paid the expired link -> new order
    second = c.post('/api/v1/payments/orders', format='json').json()['order_id']
    assert second != first and Payment.objects.get(order_id=first).status == 'failed'


def test_expired_link_that_was_paid_is_recorded_not_charged_again(bank):
    _, c = submitted_contestant()
    first = c.post('/api/v1/payments/orders', format='json').json()['order_id']
    payment = Payment.objects.get(order_id=first)
    payment.gateway_data = {**payment.gateway_data, 'link_expires_at': (now() - timedelta(minutes=1)).isoformat()}
    payment.save()
    bank.status_rows = success_row(first)
    r = c.post('/api/v1/payments/orders', format='json')
    assert r.status_code == 409                          # already paid
    assert Payment.objects.get(order_id=first).status == 'success'
    assert Payment.objects.count() == 1


def test_refund_goes_to_the_bank(bank):
    _, c = submitted_contestant()
    order_id = c.post('/api/v1/payments/orders', format='json').json()['order_id']
    bank.status_rows = success_row(order_id)
    post_form('/api/v1/payments/return/omniware', bank_return_fields(order_id))
    payment = Payment.objects.get(order_id=order_id)
    admin = make_admin('super_admin')
    a = client_for(SubjectType.ADMIN, admin.id, admin.role)

    # The bank accepts the refund but has not returned the money yet -> "requested", not counted.
    r = a.post(f'/api/v1/admin/payments/{payment.id}/refund', {'amount_paise': 40000, 'reason': 'Test'}, format='json')
    assert r.status_code == 200, r.content
    assert r.json()['refunded_paise'] == 0
    sent = bank.last('/v2/refundrequest')
    assert sent['transaction_id'] == 'TGDEMNA32405F17E1' and sent['amount'] == '400.00'
    assert sent['merchant_refund_id'] == f'{order_id[:26]}R1' and len(sent['merchant_refund_id']) <= 30
    row = Refund.objects.get()
    assert row.status == 'requested' and row.gateway_refund_id == '4351'
    # The amount still being refunded cannot be refunded twice.
    r = a.post(f'/api/v1/admin/payments/{payment.id}/refund', {'amount_paise': 999900, 'reason': 'All'}, format='json')
    assert r.status_code == 422

    bank.refund_state = 'Customer Refunded'              # the refund job sees it completed
    from payments.services import check_refunds
    assert check_refunds() == 1
    payment.refresh_from_db()
    assert payment.refunded_paise == 40000 and Refund.objects.get().status == 'completed'
    assert check_refunds() == 0                          # nothing left to check

    # A second refund gets its own id (R2), so the bank never confuses it with the first.
    r = a.post(f'/api/v1/admin/payments/{payment.id}/refund', {'amount_paise': 10000, 'reason': 'More'}, format='json')
    assert bank.last('/v2/refundrequest')['merchant_refund_id'] == f'{order_id[:26]}R2'
    assert r.json()['refunded_paise'] == 50000           # completed at once (status already "Customer Refunded")
    payment.refresh_from_db()

    bank.refund_error = 1039                             # the bank refuses -> nothing recorded
    r = a.post(f'/api/v1/admin/payments/{payment.id}/refund', {'amount_paise': 1000, 'reason': 'Test'}, format='json')
    assert r.status_code == 409 and r.json()['error']['code'] == 'payment_failed'
    payment.refresh_from_db()
    assert payment.refunded_paise == 50000 and Refund.objects.count() == 2


def test_status_api_error_shapes_are_handled(bank):
    _, c = submitted_contestant()
    order_id = c.post('/api/v1/payments/orders', format='json').json()['order_id']
    gateway = omniware.OmniwareGateway()
    payment = Payment.objects.get(order_id=order_id)
    bank.status_error = 1001                             # e.g. wrong api key -> stay pending, never "failed"
    assert gateway.fetch_status(payment).status == 'pending'
    bank.status_error = None
    bank.status_rows = [{'order_id': 'SOMETHING-ELSE', 'response_code': 0, 'amount_orig': '9999.00'}]
    assert gateway.fetch_status(payment).status == 'pending'    # rows for other orders are ignored
