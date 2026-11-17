"""Payment gateway adapters.

`MockGateway` is the development stand-in for the club's bank (provider not
chosen yet). It behaves like a hosted-payment-page bank: the browser is
redirected to a page (served by this backend, DEBUG only), and the result
comes back as a signed server-to-server callback. The real bank adapter
(Omniware / Federal Bank) lives in omniware.py and has the same four methods.
"""

import hashlib
import hmac
import json
import uuid
from dataclasses import dataclass, field

from django.conf import settings

from api.exceptions import ApiError


@dataclass
class OrderInit:
    redirect_url: str | None = None
    form_post: dict | None = None

    def as_dict(self):
        return {'redirect_url': self.redirect_url} if self.redirect_url else {'form_post': self.form_post}


@dataclass
class CallbackResult:
    order_id: str
    status: str               # success | failed | pending
    amount_paise: int
    bank_txn_id: str | None = None
    raw: dict = field(default_factory=dict)


class PaymentGateway:
    name = ''

    def create_order(self, payment, customer: dict, return_url: str) -> OrderInit:
        raise NotImplementedError

    def verify_callback(self, body: bytes, headers: dict) -> CallbackResult:
        raise NotImplementedError

    def fetch_status(self, payment) -> CallbackResult:
        raise NotImplementedError

    def refund(self, payment, amount_paise: int, reason: str, merchant_refund_id: str) -> str:
        """Request a refund. `merchant_refund_id` is unique per refund, so a retry never refunds twice."""
        raise NotImplementedError


def link_expired(payment) -> bool:
    """True when the gateway's payment link for this order can no longer be used."""
    from datetime import datetime

    from django.utils import timezone

    expires = (payment.gateway_data or {}).get('link_expires_at')
    if not expires:
        return False
    try:
        return timezone.now() >= datetime.fromisoformat(expires)
    except ValueError:
        return False


def mock_signature(payload: dict) -> str:
    message = f"{payload['order_id']}|{payload['status']}|{payload['amount_paise']}|{payload.get('bank_txn_id') or ''}"
    return hmac.new(settings.MOCK_GATEWAY_SECRET.encode(), message.encode(), hashlib.sha256).hexdigest()


class MockGateway(PaymentGateway):
    name = 'mock'

    def create_order(self, payment, customer, return_url):
        payment.gateway_data = {**(payment.gateway_data or {}), 'mock_status': 'pending', 'return_url': return_url}
        return OrderInit(redirect_url=f'{settings.API_PUBLIC_URL}/api/v1/payments/mock/{payment.order_id}')

    def verify_callback(self, body, headers):
        try:
            payload = json.loads(body.decode() or '{}')
            expected = mock_signature(payload)
        except (ValueError, KeyError, UnicodeDecodeError):
            raise ApiError('validation_error', 'Invalid callback payload')
        if not hmac.compare_digest(expected, str(payload.get('signature', ''))):
            raise ApiError('forbidden', 'Invalid callback signature')
        return CallbackResult(order_id=payload['order_id'], status=payload['status'],
                              amount_paise=int(payload['amount_paise']), bank_txn_id=payload.get('bank_txn_id'),
                              raw=payload)

    def fetch_status(self, payment):
        data = payment.gateway_data or {}
        return CallbackResult(order_id=payment.order_id, status=data.get('mock_status', 'pending'),
                              amount_paise=payment.amount_paise, bank_txn_id=data.get('bank_txn_id'))

    def refund(self, payment, amount_paise, reason, merchant_refund_id):
        return f'mock-refund-{uuid.uuid4().hex[:12]}'


def _omniware():
    from .omniware import OmniwareGateway
    return OmniwareGateway()


GATEWAYS = {'mock': MockGateway, 'omniware': _omniware}


def get_gateway(name=None) -> PaymentGateway:
    name = name or settings.PAYMENT_GATEWAY
    if name not in GATEWAYS:
        raise ApiError('payment_failed', 'This payment gateway is not configured')
    return GATEWAYS[name]()
