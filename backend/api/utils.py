"""Small shared helpers: client IP, IST dates, money."""

from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from django.utils import timezone

IST = ZoneInfo('Asia/Kolkata')


def client_ip(request):
    """Client address. Behind the production proxy, configure the proxy to set REMOTE_ADDR."""
    return request.META.get('REMOTE_ADDR', '') or ''


def now():
    return timezone.now()


def today_ist():
    return timezone.localtime(timezone.now(), IST).date()


def ist_day_start(day: date):
    return datetime.combine(day, time.min, tzinfo=IST)


def ist_day_end_exclusive(day: date):
    return ist_day_start(day) + timedelta(days=1)


def parse_ist_date(value):
    """Parse 'YYYY-MM-DD' (an IST calendar day). Returns None when empty or invalid."""
    if not value:
        return None
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


def apply_date_range(queryset, field, request):
    """Filter by ?date_from/&date_to= interpreted as IST calendar days (inclusive)."""
    start = parse_ist_date(request.query_params.get('date_from'))
    end = parse_ist_date(request.query_params.get('date_to'))
    if start:
        queryset = queryset.filter(**{f'{field}__gte': ist_day_start(start)})
    if end:
        queryset = queryset.filter(**{f'{field}__lt': ist_day_end_exclusive(end)})
    return queryset


def ist_date(dt):
    return timezone.localtime(dt, IST).date() if dt else None


def percent_of(amount_paise: int, percent) -> int:
    """Integer paise of a percentage, rounded half-up."""
    value = (Decimal(amount_paise) * Decimal(str(percent)) / Decimal(100)).quantize(Decimal('1'), rounding=ROUND_HALF_UP)
    return int(value)


def age_on(dob: date, on: date) -> int:
    years = on.year - dob.year
    if (on.month, on.day) < (dob.month, dob.day):
        years -= 1
    return years
