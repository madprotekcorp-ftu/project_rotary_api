"""Site content (draft/publish), validation of the event key, and the public site document."""

from django.utils.dateparse import parse_datetime

from api.exceptions import validation_error
from api.validators import is_email, is_https_url, is_mobile

from .models import CONTENT_KEYS, SiteContent

EVENT_DEFAULTS = {
    'name': 'Mrs. Hosur 2027', 'subtitle': None, 'tagline': None, 'finale_at': None, 'finale_ends_at': None,
    'venue': {'name': None, 'city': None, 'address': None, 'map_embed_url': None, 'directions_url': None},
    'organiser': None, 'contacts': [], 'whatsapp': None,
    'socials': {'instagram': None, 'facebook': None, 'youtube': None},
}


def published(key):
    row = SiteContent.objects.filter(key=key).first()
    return row.data if row and row.data is not None else None


def event_data():
    data = published('event') or {}
    venue = {**EVENT_DEFAULTS['venue'], **(data.get('venue') or {})}
    socials = {**EVENT_DEFAULTS['socials'], **(data.get('socials') or {})}
    out = {**EVENT_DEFAULTS, **data, 'venue': venue, 'socials': socials}
    out['name'] = out.get('name') or EVENT_DEFAULTS['name']
    out['contacts'] = out.get('contacts') or []
    for key in ('subtitle', 'tagline', 'organiser', 'whatsapp'):
        out[key] = out.get(key) or None
    for key in ('map_embed_url', 'directions_url', 'name', 'city', 'address'):
        venue[key] = venue.get(key) or None
    return out


def _check_dt(value, name, errors):
    if value in (None, ''):
        return None
    parsed = parse_datetime(str(value))
    if parsed is None or parsed.tzinfo is None:
        errors[name] = 'Enter a date and time with a time zone offset'
    return value


def validate(key, data):
    if key not in CONTENT_KEYS:
        raise validation_error({'key': 'Unknown content section'})
    if not isinstance(data, dict):
        raise validation_error({'data': 'Must be an object'})
    errors = {}
    if key == 'event':
        _check_dt(data.get('finale_at'), 'finale_at', errors)
        _check_dt(data.get('finale_ends_at'), 'finale_ends_at', errors)
        venue = data.get('venue') or {}
        for name in ('map_embed_url', 'directions_url'):
            value = venue.get(name)
            if value and not is_https_url(value):
                errors[f'venue.{name}'] = 'Links must start with https://'
        for name, value in (data.get('socials') or {}).items():
            if value and not is_https_url(value):
                errors[f'socials.{name}'] = 'Links must start with https://'
        whatsapp = data.get('whatsapp')
        if whatsapp and not (len(str(whatsapp)) == 12 and str(whatsapp).startswith('91')
                             and is_mobile(str(whatsapp)[2:])):
            errors['whatsapp'] = 'Enter 91 followed by a 10-digit mobile number'
        for index, contact in enumerate(data.get('contacts') or []):
            if contact.get('phone') and not is_mobile(contact['phone']):
                errors[f'contacts.{index}.phone'] = 'Enter a valid 10-digit mobile number'
            if contact.get('email') and not is_email(contact['email']):
                errors[f'contacts.{index}.email'] = 'Enter a valid email'
    elif key.startswith('page:'):
        if not str(data.get('title', '')).strip():
            errors['title'] = 'Enter a title'
        if not isinstance(data.get('body_markdown', ''), str):
            errors['body_markdown'] = 'Must be text'
    elif key in ('guests', 'faqs', 'gallery'):
        if not isinstance(data.get('items', []), list):
            errors['items'] = 'Must be a list'
    if errors:
        raise validation_error(errors)
    return data


def content_out(row, key):
    if row is None:
        return {'key': key, 'data': {}, 'status': 'draft', 'updated_at': None}
    has_draft = row.draft_data is not None
    return {'key': key, 'data': row.draft_data if has_draft else (row.data or {}),
            'status': 'draft' if has_draft or row.data is None else 'published', 'updated_at': row.updated_at}


def save(key, data, publish, admin):
    validate(key, data)
    row, _ = SiteContent.objects.select_for_update().get_or_create(key=key)
    before = {'data': row.data, 'draft_data': row.draft_data}
    if key == 'event' and row.data:
        # Fields the editor does not show (e.g. subtitle) are kept from the stored data.
        data = {**(row.data or {}), **data}
    if publish:
        row.data, row.draft_data, row.status = data, None, 'published'
    else:
        row.draft_data, row.status = data, 'draft'
    row.updated_by = admin
    row.save()
    return row, before
