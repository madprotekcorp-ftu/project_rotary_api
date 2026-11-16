"""Contract list envelope: {"items": [...], "page": 1, "page_size": 25, "total": 123}."""

from rest_framework.response import Response

DEFAULT_PAGE_SIZE = 25
MAX_PAGE_SIZE = 100


def _int(value, default, minimum, maximum):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, number))


def page_params(request):
    page = _int(request.query_params.get('page'), 1, 1, 10_000_000)
    size = _int(request.query_params.get('page_size'), DEFAULT_PAGE_SIZE, 1, MAX_PAGE_SIZE)
    return page, size


def paginate(request, queryset, serialize):
    """Slice a queryset (or list) and return the contract envelope.

    A page past the end returns an empty ``items`` list (not 404).
    """
    page, size = page_params(request)
    total = queryset.count() if hasattr(queryset, 'count') and not isinstance(queryset, list) else len(queryset)
    start = (page - 1) * size
    rows = list(queryset[start:start + size])
    return Response({'items': [serialize(row) for row in rows], 'page': page, 'page_size': size, 'total': total})
