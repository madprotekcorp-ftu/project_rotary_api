import mimetypes

from django.db import connection
from django.http import FileResponse, HttpResponse, JsonResponse

from . import storage


def health(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
        database = 'ok'
    except Exception:  # noqa: BLE001
        database = 'error'
    status = 200 if database == 'ok' else 503
    return JsonResponse({'status': 'ok' if status == 200 else 'degraded', 'database': database}, status=status)


def signed_file(request, token):
    """Serves a private file for a valid, unexpired signed URL (10 minutes by default)."""
    resolved = storage.resolve_signed(token)
    if not resolved:
        return HttpResponse(status=404)
    key, mime = resolved
    if not storage.private_exists(key):
        return HttpResponse(status=404)
    content_type = mime or mimetypes.guess_type(key)[0] or 'application/octet-stream'
    response = FileResponse(storage.open_private(key), content_type=content_type)
    response['Cache-Control'] = 'private, max-age=60'
    response['X-Content-Type-Options'] = 'nosniff'
    return response
