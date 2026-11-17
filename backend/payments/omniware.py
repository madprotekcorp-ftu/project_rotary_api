"""Omniware payment gateway adapter (Federal Bank).

Follows "Payment Gateway APIs for integration" v2.0.1 plus behaviour observed on the
test kit (17 Nov 2026):

* Payment link: two-step `/v2/getpaymentrequesturl` -> `redirect_url` (no secrets reach the browser).
* Browser return: Omniware POSTs form fields to `return_url` / `return_url_failure` /
  `return_url_cancel`. These point at our backend (`/api/v1/payments/return/omniware`),
  which checks the hash and then redirects the browser to the frontend return page.
* Server-to-server webhook: same fields, POSTed to the "Payment Callback URL" set in the
  Omniware dashboard (`/api/v1/payments/callback/omniware`).
* Success is only ever recorded after `/v2/paymentstatus` confirms it (see services.handle_callback).
* Errors come back with HTTP 200 and an `error` object, so the body is always inspected.
* Hash (appendix 2): SHA-512 of `SALT|v1|v2|...` over non-empty values sorted by key, upper case.
  The status API's own response hash uses an undocumented format (does not match appendix 2),
  so it is not checked; that call is made directly over HTTPS with our API key.
"""

import hashlib
import hmac
import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.utils import timezone

from api.exceptions import ApiError

from .gateways import CallbackResult, OrderInit, PaymentGateway, link_expired

logger = logging.getLogger('mrs_hosur')

SUCCESS_CODE = 0
# Codes that mean "not finished yet" rather than "failed" (appendix 4).
PENDING_CODES = {1006, 1028, 1030, 1047, 1050, 1088}
TIMEOUT_SECONDS = 20


def make_hash(params: dict, salt: str) -> str:
    data = salt
    for key in sorted(params):
        value = params[key]
        value = '' if value is None else str(value)
        if len(value) > 0:
            data += '|' + value.strip()
    return hashlib.sha512(data.encode('utf-8')).hexdigest().upper()


def to_rupees(paise: int) -> str:
    return f'{Decimal(paise) / 100:.2f}'


def to_paise(rupees) -> int | None:
    try:
        value = Decimal(str(rupees)) * 100
    except (InvalidOperation, TypeError):
        return None
    return int(value) if value == value.to_integral_value() else None


def map_code(code) -> str:
    try:
        code = int(code)
    except (TypeError, ValueError):
        return 'pending'
    if code == SUCCESS_CODE:
        return 'success'
    return 'pending' if code in PENDING_CODES else 'failed'


class OmniwareGateway(PaymentGateway):
    name = 'omniware'

    def __init__(self):
        self.base_url = settings.OMNIWARE_BASE_URL.rstrip('/')
        self.api_key = settings.OMNIWARE_API_KEY
        self.salt = settings.OMNIWARE_SALT
        if not (self.base_url and self.api_key and self.salt):
            raise ApiError('payment_failed', 'The payment gateway is not configured')

    # ------------------------------------------------------------ transport

    def _post(self, path: str, params: dict) -> dict:
        """POST form fields with the request hash. Returns the parsed JSON body."""
        body = urllib.parse.urlencode({**params, 'hash': make_hash(params, self.salt)}).encode()
        request = urllib.request.Request(
            self.base_url + path, data=body, method='POST',
            headers={'Content-Type': 'application/x-www-form-urlencoded', 'Accept': 'application/json'})
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            raw = exc.read()
        try:
            data = json.loads(raw)
        except ValueError:
            logger.error('Omniware %s returned non-JSON (%d bytes)', path, len(raw))
            raise ApiError('payment_failed', 'The payment gateway did not respond correctly')
        if not isinstance(data, dict):
            raise ApiError('payment_failed', 'The payment gateway did not respond correctly')
        return data

    # ------------------------------------------------------------ adapter methods

    def create_order(self, payment, customer, return_url):
        back = f'{settings.API_PUBLIC_URL}/api/v1/payments/return/{self.name}'
        minutes = max(15, int(settings.OMNIWARE_LINK_MINUTES))
        params = {
            'api_key': self.api_key,
            'order_id': payment.order_id,
            'mode': settings.OMNIWARE_MODE,
            'amount': to_rupees(payment.amount_paise),
            'currency': 'INR',
            'description': ('Mrs. Hosur 2027 registration fee' if payment.purpose == 'registration'
                            else 'Mrs. Hosur 2027 Grand Finale passes'),
            'name': (customer.get('name') or 'Customer')[:100],
            'email': (customer.get('email') or '')[:100],
            'phone': customer.get('mobile') or '',
            'city': (customer.get('city') or settings.OMNIWARE_DEFAULT_CITY)[:50],
            'country': 'IND',
            'zip_code': customer.get('zip_code') or settings.OMNIWARE_DEFAULT_ZIP,
            'return_url': back,
            'return_url_failure': back,
            'return_url_cancel': back,
            'expiry_in_minutes': str(minutes),
            'udf1': payment.purpose,
            'udf2': str(payment.id),
        }
        data = self._post('/v2/getpaymentrequesturl', params)
        link = (data.get('data') or {}).get('url')
        if not link:
            error = data.get('error') or {}
            logger.error('Omniware link failed for %s: %s %s', payment.order_id, error.get('code'), error.get('message'))
            raise ApiError('payment_failed', 'Could not start the payment. Please try again.')
        payment.gateway_data = {
            **(payment.gateway_data or {}),
            'return_url': return_url,                    # the frontend page the browser goes back to
            'link_uuid': data['data'].get('uuid'),
            'link_expires_at': (timezone.now() + timedelta(minutes=minutes)).isoformat(),
        }
        return OrderInit(redirect_url=link)

    def verify_callback(self, body, headers):
        """Browser return or webhook: form fields + hash. Raises on a missing or wrong hash."""
        try:
            fields = {k: v[0] if v else '' for k, v in
                      urllib.parse.parse_qs(body.decode('utf-8'), keep_blank_values=True).items()}
        except UnicodeDecodeError:
            raise ApiError('validation_error', 'Invalid callback payload')
        received = fields.pop('hash', '')
        if not received or not fields.get('order_id'):
            raise ApiError('forbidden', 'Invalid callback signature')
        if not hmac.compare_digest(make_hash(fields, self.salt), received.upper()):
            raise ApiError('forbidden', 'Invalid callback signature')
        return CallbackResult(
            order_id=fields['order_id'],
            status=map_code(fields.get('response_code')),
            amount_paise=to_paise(fields.get('amount_orig') or fields.get('amount')) or 0,
            bank_txn_id=fields.get('transaction_id') or None,
            raw=fields,
        )

    def fetch_status(self, payment):
        data = self._post('/v2/paymentstatus', {'api_key': self.api_key, 'order_id': payment.order_id})
        pending = CallbackResult(order_id=payment.order_id, status='pending', amount_paise=payment.amount_paise)
        if 'error' in data:
            code = (data.get('error') or {}).get('code')
            if str(code) in ('1028', '1050') and link_expired(payment):
                # No transaction exists and the link can no longer be used: nobody paid.
                return CallbackResult(order_id=payment.order_id, status='failed', amount_paise=payment.amount_paise)
            if map_code(code) != 'pending':
                logger.error('Omniware status error for %s: %s', payment.order_id, code)
            return pending                    # unknown errors never turn a payment into "failed"
        rows = [r for r in data.get('data') or [] if str(r.get('order_id')) == payment.order_id]
        for row in rows:
            if map_code(row.get('response_code')) == 'success':
                return CallbackResult(
                    order_id=payment.order_id, status='success',
                    # amount_orig = what we asked for; amount may include a customer surcharge
                    amount_paise=to_paise(row.get('amount_orig') or row.get('amount')) or 0,
                    bank_txn_id=row.get('transaction_id') or None, raw=row)
        if rows and all(map_code(r.get('response_code')) == 'failed' for r in rows):
            return CallbackResult(order_id=payment.order_id, status='failed', amount_paise=payment.amount_paise,
                                  bank_txn_id=None, raw=rows[-1])
        return pending

    def refund(self, payment, amount_paise, reason):
        if not payment.bank_txn_id:
            raise ApiError('payment_failed', 'This payment has no bank transaction to refund')
        number = len((payment.gateway_data or {}).get('refunds', [])) + 1
        # Same id on a retry -> Omniware returns the earlier refund instead of refunding twice.
        merchant_refund_id = f'{payment.order_id[:26]}R{number}'
        data = self._post('/v2/refundrequest', {
            'api_key': self.api_key,
            'transaction_id': payment.bank_txn_id,
            'merchant_refund_id': merchant_refund_id,
            'amount': to_rupees(amount_paise),
            'description': reason[:500],
        })
        result = data.get('data') or {}
        if not result.get('refund_id'):
            error = data.get('error') or {}
            logger.error('Omniware refund failed for %s: %s %s', payment.order_id, error.get('code'), error.get('message'))
            raise ApiError('payment_failed', f"The bank refused the refund: {error.get('message') or 'unknown error'}")
        return f"omniware:{result['refund_id']}:{merchant_refund_id}"

    def refund_status(self, payment) -> list:
        """Refunds recorded at Omniware for this payment (status e.g. 'Customer Refunded')."""
        data = self._post('/v2/refundstatus', {'api_key': self.api_key, 'transaction_id': payment.bank_txn_id})
        rows = data.get('data') or []
        rows = rows if isinstance(rows, list) else [rows]
        return [d for row in rows for d in row.get('refund_details') or []]
