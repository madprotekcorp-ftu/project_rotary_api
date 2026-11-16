from datetime import timedelta

from rest_framework.test import APIClient

from api.utils import now
from events.models import Coupon
from tickets.models import Ticket, TicketCategory, TicketOrder
from tickets.services import expire_holds

from .conftest import contestant_client, fill_registration, pay_with_mock_bank


def open_category(name='Gold', capacity=3, price=149900, max_per_order=4):
    cat = TicketCategory.objects.get(name=name)
    cat.capacity, cat.price_paise, cat.max_per_order, cat.is_active = capacity, price, max_per_order, True
    cat.save()
    return cat


def buy(client, cat, quantity=1, coupon=None):
    return client.post('/api/v1/tickets/orders', {'category_id': str(cat.id), 'quantity': quantity,
                                                  'buyer': {'name': 'Ravi', 'email': 'ravi@example.com'},
                                                  'coupon_code': coupon}, format='json')


def mock_pay(order_body, outcome='success'):
    from payments.models import Payment
    payment = Payment.objects.get(ticket_order_id=order_body['order_id'])
    assert APIClient().post(f'/api/v1/payments/mock/{payment.order_id}', {'outcome': outcome}).status_code == 302


def test_public_categories_order_and_status(api):
    body = api.get('/api/v1/public/ticket-categories').json()
    assert [i['name'] for i in body['items']] == ['VIP', 'Platinum', 'Gold', 'Bronze']
    assert body['tickets_on_sale'] is False and all(i['status'] == 'closed' for i in body['items'])
    open_category()
    gold = [i for i in api.get('/api/v1/public/ticket-categories').json()['items'] if i['name'] == 'Gold'][0]
    assert gold['status'] == 'on_sale' and gold['available'] == 3


def test_purchase_hold_pay_scan(admin_client):
    cat = open_category(capacity=2)
    _, buyer = contestant_client('9111111111')
    r = buy(buyer, cat, 3)
    assert r.status_code == 409 and r.json()['error']['code'] == 'sold_out'
    r = buy(buyer, cat, 5)
    assert r.json()['error']['code'] == 'exceeds_max_per_order'
    r = buy(buyer, cat, 2)
    assert r.status_code == 201 and r.json()['status'] == 'pending' and 'redirect_url' in r.json()
    order = r.json()

    _, other = contestant_client('9222222222')
    assert buy(other, cat, 1).json()['error']['code'] == 'sold_out'       # held passes are not available

    mock_pay(order)
    status = buyer.get(f"/api/v1/tickets/orders/{order['order_id']}").json()
    assert status['status'] == 'paid' and len(status['tickets']) == 2
    code = status['tickets'][0]['code']
    assert buyer.get(f"/api/v1/me/tickets/{status['tickets'][0]['id']}.pdf").content.startswith(b'%PDF')
    assert len(buyer.get('/api/v1/me/tickets').json()) == 1

    r = admin_client.post('/api/v1/admin/checkin/scan', {'qr_token': code}, format='json')
    assert r.status_code == 200 and r.json()['kind'] == 'ticket' and r.json()['ticket']['category'] == 'Gold'
    r = admin_client.post('/api/v1/admin/checkin/scan', {'qr_token': code}, format='json')
    assert r.status_code == 409 and r.json()['error']['code'] == 'ticket_used'
    assert admin_client.post('/api/v1/admin/checkin/scan', {'qr_token': 'nope'}, format='json').status_code == 404

    stats = admin_client.get('/api/v1/admin/tickets/stats').json()
    gold = [c for c in stats['per_category'] if c['name'] == 'Gold'][0]
    assert gold['sold'] == 2 and gold['checked_in'] == 1 and gold['revenue_paise'] == 299800


def test_hold_expiry_releases_passes():
    cat = open_category(capacity=1)
    _, buyer = contestant_client('9333333333')
    order = buy(buyer, cat, 1).json()
    TicketOrder.objects.filter(pk=order['order_id']).update(expires_at=now() - timedelta(minutes=1))
    assert expire_holds() == 1
    assert buyer.get(f"/api/v1/tickets/orders/{order['order_id']}").json()['status'] == 'expired'
    _, other = contestant_client('9444444444')
    assert buy(other, cat, 1).status_code == 201


def test_late_payment_after_expiry_is_refunded_when_sold_out():
    cat = open_category(capacity=1)
    _, first = contestant_client('9555555555')
    late = buy(first, cat, 1).json()
    TicketOrder.objects.filter(pk=late['order_id']).update(expires_at=now() - timedelta(minutes=1))
    expire_holds()
    _, second = contestant_client('9666666666')
    mock_pay(buy(second, cat, 1).json())          # second buyer takes the last pass
    mock_pay(late)                                # first buyer's bank confirms late
    assert first.get(f"/api/v1/tickets/orders/{late['order_id']}").json()['status'] == 'refunded'


def test_coupon_complimentary_cancel_and_refund(admin_client):
    cat = open_category(capacity=10, price=100000)
    Coupon.objects.create(code='ANGELS10', discount_percent=10, max_uses=1)
    _, buyer = contestant_client('9777777777')
    r = buy(buyer, cat, 2, 'angels10')
    assert r.status_code == 201 and r.json()['amount_paise'] == 180000
    mock_pay(r.json())
    assert Coupon.objects.get(code='ANGELS10').used == 1
    assert buy(buyer, cat, 1, 'ANGELS10').status_code == 422               # fully used

    r = admin_client.post('/api/v1/admin/tickets/complimentary',
                          {'category_id': str(cat.id), 'quantity': 2, 'name': 'Guest', 'mobile': '9888888888',
                           'email': None, 'note': 'Sponsor'}, format='json')
    assert r.status_code == 201 and r.json()['amount_paise'] == 0 and len(r.json()['tickets']) == 2
    _, guest = contestant_client('9888888888')
    assert guest.get('/api/v1/me/tickets').json()[0]['amount_paise'] == 0     # visible when the guest logs in

    ticket_id = r.json()['tickets'][0]['id']
    assert admin_client.post(f'/api/v1/admin/tickets/{ticket_id}/cancel', {'reason': 'Duplicate'},
                             format='json').json()['status'] == 'cancelled'
    paid = TicketOrder.objects.get(contestant__mobile='9777777777', status='paid')
    r = admin_client.post(f'/api/v1/admin/ticket-orders/{paid.id}/refund', {'amount_paise': 180000, 'reason': 'Ask'},
                          format='json')
    assert r.status_code == 200 and r.json()['status'] == 'refunded'
    assert not Ticket.objects.filter(order=paid, status='valid').exists()
    export = admin_client.get('/api/v1/admin/ticket-orders/export?format=xlsx')
    assert export.status_code == 200 and export.content[:2] == b'PK'


def test_category_capacity_cannot_drop_below_sold(admin_client):
    cat = open_category(capacity=5)
    _, buyer = contestant_client('9123412341')
    mock_pay(buy(buyer, cat, 3).json())
    body = {'description': 'Front rows', 'price_paise': 149900, 'capacity': 2, 'max_per_order': 4,
            'sale_starts_at': None, 'sale_ends_at': None, 'is_active': True}
    r = admin_client.put(f'/api/v1/admin/ticket-categories/{cat.id}', body, format='json')
    assert r.status_code == 409 and 'capacity' in r.json()['error']['fields']
    body['capacity'] = 3
    assert admin_client.put(f'/api/v1/admin/ticket-categories/{cat.id}', body, format='json').status_code == 200


def test_contestant_checkin_finalists_only(admin_client):
    _, c = contestant_client()
    fill_registration(c)
    reg = c.post('/api/v1/me/registration/submit', {'payment_mode': 'online'}, format='json').json()
    pay_with_mock_bank(c)
    assert c.get('/api/v1/me/epass.pdf').status_code == 403
    r = admin_client.post(f"/api/v1/admin/registrations/{reg['id']}/status", {'status': 'shortlisted', 'note': ''},
                          format='json')
    assert r.status_code == 200
    from registrations.models import Registration
    token = Registration.objects.get(pk=reg['id']).qr_token
    assert c.get('/api/v1/me/epass.pdf').content.startswith(b'%PDF')
    r = admin_client.post('/api/v1/admin/checkin/scan', {'qr_token': token}, format='json')
    assert r.json()['kind'] == 'contestant' and r.json()['already_checked_in'] is False
    r = admin_client.post('/api/v1/admin/checkin/scan', {'qr_token': token}, format='json')
    assert r.status_code == 200 and r.json()['already_checked_in'] is True
    assert admin_client.get('/api/v1/admin/checkin/stats').json() == {'expected': 1, 'checked_in': 1}
