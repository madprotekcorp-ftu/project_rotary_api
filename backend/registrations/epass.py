"""Contestant e-pass PDF (spec 5.3): event name, contestant name and photo, reg no, QR(qr_token), date, venue."""

from django.utils import timezone
from django.utils.dateparse import parse_datetime

from api.pdf import build_pdf
from api.storage import read_private
from content.services import event_data

from .models import FileKind


def finale_text(event):
    finale = parse_datetime(str(event.get('finale_at') or ''))
    if finale is None:
        return 'To be announced'
    return timezone.localtime(finale).strftime('%d %B %Y, %I:%M %p')


def venue_text(event):
    venue = event.get('venue') or {}
    return ', '.join(v for v in (venue.get('name'), venue.get('city')) if v) or 'To be announced'


def epass_pdf(reg) -> bytes:
    event = event_data()
    photo = reg.files.filter(kind=FileKind.PHOTO).order_by('created_at').first()
    photo_bytes = None
    if photo:
        try:
            photo_bytes = read_private(photo.storage_key)
        except (OSError, ValueError):
            photo_bytes = None
    return build_pdf(
        'Contestant e-pass',
        [('Event', event.get('name') or 'Mrs. Hosur 2027'), ('Name', reg.full_name),
         ('Registration number', reg.reg_no), ('Grand Finale', finale_text(event)), ('Venue', venue_text(event))],
        photo=photo_bytes, qr_data=reg.qr_token,
        footer='Personal pass. Show it at the entrance with your ID proof.',
    )
