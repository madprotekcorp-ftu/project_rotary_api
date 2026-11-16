"""Real parallel transactions on MySQL: capacity and registration numbers must hold under load."""

import threading

import pytest
from django.db import connection

from accounts.models import Contestant
from events.models import EventSettings
from registrations.models import Registration
from tickets.models import TicketCategory, TicketOrder
from tickets.services import create_order

from .conftest import contestant_client, fill_registration


def _run_parallel(functions):
    results, errors = [], []

    def wrap(fn):
        try:
            results.append(fn())
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
        finally:
            connection.close()

    threads = [threading.Thread(target=wrap, args=(fn,)) for fn in functions]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results, errors


@pytest.mark.django_db(transaction=True)
def test_last_passes_cannot_be_oversold(settings):
    settings.PAYMENT_GATEWAY = 'mock'
    from tickets.services import seed_categories
    EventSettings.load()
    seed_categories()
    cat = TicketCategory.objects.get(name='VIP')
    cat.capacity, cat.price_paise, cat.max_per_order, cat.is_active = 3, 0, 1, True   # free: no gateway call
    cat.save()
    buyers = [Contestant.objects.create(mobile=f'97000000{i:02d}') for i in range(8)]

    def attempt(buyer):
        return lambda: create_order(buyer, {'category_id': str(cat.id), 'quantity': 1,
                                            'buyer': {'name': 'Buyer', 'email': 'b@example.com'}})

    results, errors = _run_parallel([attempt(b) for b in buyers])
    assert len(results) == 3
    assert all(getattr(e, 'code', None) == 'sold_out' for e in errors), errors
    assert TicketOrder.objects.filter(category=cat, status='paid').count() == 3
    numbers = list(TicketOrder.objects.values_list('order_no', flat=True))
    assert len(numbers) == len(set(numbers))


@pytest.mark.django_db(transaction=True)
def test_parallel_submits_get_unique_gap_free_reg_numbers(settings):
    from messaging.services import seed_templates
    EventSettings.load()
    seed_templates()
    clients = []
    for i in range(6):
        _, c = contestant_client(f'96000000{i:02d}')
        fill_registration(c, email=f'p{i}@example.com')
        clients.append(c)
    results, errors = _run_parallel([
        (lambda c=c: c.post('/api/v1/me/registration/submit', {'payment_mode': 'online'}, format='json'))
        for c in clients])
    assert not errors and all(r.status_code == 200 for r in results)
    numbers = sorted(Registration.objects.values_list('reg_no', flat=True))
    assert numbers == [f'RCA27-{n:04d}' for n in range(1, 7)]
