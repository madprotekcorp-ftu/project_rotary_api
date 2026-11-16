"""Registration rules (backend spec "Registration rules" and "Files")."""

import secrets
import uuid
from datetime import date

from django.db import IntegrityError, transaction

from api import storage
from api.exceptions import ApiError, validation_error
from api.uploads import read_upload
from api.utils import age_on, client_ip, now, today_ist
from api.validators import clean_instagram, is_email, is_mobile, word_count
from events.models import EventSettings
from messaging.services import registration_recipient, send_after_commit

from .models import FileKind, PaymentStatus, RegStatus, Registration, RegistrationFile, StatusHistory

EDITABLE_STATUSES = {RegStatus.DRAFT, RegStatus.NEEDS_CHANGES}
SEAT_HOLDING_PAYMENT = (PaymentStatus.SUCCESS, PaymentStatus.OFFLINE_PENDING)
MAX_FILES = {FileKind.PHOTO: 5, FileKind.PAYMENT_ACK: 5, FileKind.ID_PROOF: 1}

TEXT_LIMITS = {
    'full_name': 120, 'occupation': 120, 'city': 80, 'education': 120, 'profession': 120,
    'hobbies': 1000, 'talents': 1000, 'awards': 1000, 'address': 2000,
}
DECLARATIONS = ['decl_info_correct', 'decl_rules', 'decl_rehearsals', 'decl_media_consent',
                'decl_no_guarantee', 'decl_terms']
ENUMS = {
    'marital_status': {'married', 'unmarried'},
    'id_proof_type': {'aadhaar', 'pan', 'dl', 'voter_id'},
    'payment_mode': {'online', 'offline'},
}


# ---------------------------------------------------------------- helpers

def get_or_create_draft(contestant) -> Registration:
    reg = Registration.objects.filter(contestant=contestant).first()
    if reg:
        return reg
    try:
        with transaction.atomic():
            return Registration.objects.create(contestant=contestant, mobile=contestant.mobile)
    except IntegrityError:
        return Registration.objects.get(contestant=contestant)


def deadline_passed(settings_row) -> bool:
    return bool(settings_row.registration_deadline and now() >= settings_row.registration_deadline)


def seats_used() -> int:
    """Backend spec: submitted registrations with payment success or offline_pending."""
    return (Registration.objects.filter(submitted_at__isnull=False, payment_status__in=SEAT_HOLDING_PAYMENT)
            .exclude(status=RegStatus.WAITLISTED).count())


def add_history(reg, from_status, to_status, note=None, admin=None):
    StatusHistory.objects.create(registration=reg, from_status=from_status, to_status=to_status,
                                 note=note or None, actor_admin=admin)


# ---------------------------------------------------------------- PATCH (draft saves)

def _validate_fields(data: dict) -> dict:
    """Validate only the fields that were sent. Read-only fields are ignored."""
    clean, errors = {}, {}
    for name, limit in TEXT_LIMITS.items():
        if name in data:
            value = '' if data[name] is None else str(data[name]).strip()
            if len(value) > limit:
                errors[name] = f'Must be at most {limit} characters'
            clean[name] = value
    if 'dob' in data:
        value = data['dob']
        if value in (None, ''):
            clean['dob'] = None
        else:
            try:
                dob = date.fromisoformat(str(value))
                if dob >= today_ist():
                    errors['dob'] = 'Date of birth must be in the past'
                clean['dob'] = dob
            except ValueError:
                errors['dob'] = 'Enter a valid date (YYYY-MM-DD)'
    for name, allowed in ENUMS.items():
        if name in data:
            value = data[name] or ''
            if value and value not in allowed:
                errors[name] = 'Choose a valid option'
            clean[name] = value
    if 'whatsapp' in data:
        value = str(data['whatsapp'] or '').strip()
        if value and not is_mobile(value):
            errors['whatsapp'] = 'Enter a valid 10-digit WhatsApp number'
        clean['whatsapp'] = value
    if 'email' in data:
        value = str(data['email'] or '').strip().lower()
        if value and (not is_email(value) or len(value) > 254):
            errors['email'] = 'Enter a valid email'
        clean['email'] = value
    if 'instagram' in data:
        value = clean_instagram(str(data['instagram'] or ''))
        if len(value) > 60:
            errors['instagram'] = 'Must be at most 60 characters'
        clean['instagram'] = value
    if 'intro' in data:
        value = str(data['intro'] or '').strip()
        if value and not (100 <= word_count(value) <= 150):
            errors['intro'] = 'Write 100 to 150 words'
        clean['intro'] = value
    if 'pageant_before' in data:
        value = data['pageant_before']
        if value is not None and not isinstance(value, bool):
            errors['pageant_before'] = 'Must be true, false or null'
        clean['pageant_before'] = value
    for name in DECLARATIONS:
        if name in data:
            if not isinstance(data[name], bool):
                errors[name] = 'Must be true or false'
            clean[name] = bool(data[name])
    if 'step' in data:
        try:
            step = int(data['step'])
            if not 1 <= step <= 7:
                raise ValueError
            clean['step'] = step
        except (TypeError, ValueError):
            errors['step'] = 'Must be a number from 1 to 7'
    if errors:
        raise validation_error(errors)
    return clean


def _assert_editable(reg, settings_row):
    if reg.status not in EDITABLE_STATUSES:
        raise ApiError('forbidden', "This registration can't be edited now")
    if deadline_passed(settings_row):
        raise ApiError('registration_closed')


def update_draft(reg: Registration, data: dict) -> Registration:
    clean = _validate_fields(data)
    with transaction.atomic():
        reg = Registration.objects.select_for_update().get(pk=reg.pk)
        _assert_editable(reg, EventSettings.load())
        for name, value in clean.items():
            setattr(reg, name, value)
        reg.save()
    return reg


# ---------------------------------------------------------------- files

def add_file(reg: Registration, kind: str, uploaded) -> RegistrationFile:
    if kind not in FileKind.values:
        raise validation_error({'kind': 'Choose photo, id_proof or payment_ack'})
    data, ext, mime = read_upload(uploaded, kind)
    key = f'registrations/{reg.id}/{kind}/{uuid.uuid4().hex}.{ext}'
    old_keys = []
    with transaction.atomic():
        reg = Registration.objects.select_for_update().get(pk=reg.pk)
        _assert_editable(reg, EventSettings.load())
        existing = list(reg.files.filter(kind=kind))
        if kind == FileKind.ID_PROOF:
            old_keys = [f.storage_key for f in existing]
            for f in existing:
                f.delete()
        elif len(existing) >= MAX_FILES[kind]:
            raise validation_error({'file': f'You can upload at most {MAX_FILES[kind]} files of this kind'})
        storage.save_private(key, data)
        row = RegistrationFile.objects.create(
            registration=reg, kind=kind, storage_key=key, mime=mime, size_bytes=len(data),
            original_name=(getattr(uploaded, 'name', '') or '')[:255],
        )
    for old in old_keys:
        storage.delete_private(old)
    return row


def delete_file(reg: Registration, file_id) -> None:
    with transaction.atomic():
        reg = Registration.objects.select_for_update().get(pk=reg.pk)
        _assert_editable(reg, EventSettings.load())
        row = reg.files.filter(pk=file_id).first()
        if row is None:
            raise ApiError('not_found')
        key = row.storage_key
        row.delete()
    storage.delete_private(key)


# ---------------------------------------------------------------- submit

def _full_validation(reg: Registration, payment_mode: str):
    errors = {}
    required = {
        'full_name': 'Enter your full name', 'city': 'Enter your city or town',
        'whatsapp': 'Enter your WhatsApp number', 'email': 'Enter your email',
        'instagram': 'Enter your Instagram ID', 'intro': 'Introduce yourself in 100 to 150 words',
        'marital_status': 'Choose your marital status', 'id_proof_type': 'Choose the ID proof type',
    }
    for name, message in required.items():
        if not getattr(reg, name):
            errors[name] = message
    if not reg.dob:
        errors['dob'] = 'Enter your date of birth'
    if reg.intro and not (100 <= word_count(reg.intro) <= 150):
        errors['intro'] = 'Write 100 to 150 words'
    for name in DECLARATIONS:
        if not getattr(reg, name):
            errors[name] = 'Please accept this declaration'
    counts = {kind: 0 for kind in FileKind.values}
    for f in reg.files.all():
        counts[f.kind] += 1
    if not 1 <= counts[FileKind.PHOTO] <= 5:
        errors['photos'] = 'Upload 1 to 5 photographs'
    if counts[FileKind.ID_PROOF] != 1:
        errors['id_proof'] = 'Upload your ID proof'
    if payment_mode == 'offline' and not 1 <= counts[FileKind.PAYMENT_ACK] <= 5:
        errors['payment_ack'] = 'Upload 1 to 5 payment acknowledgements'
    if errors:
        raise validation_error(errors)


def submit(reg: Registration, payment_mode: str, request) -> Registration:
    if payment_mode not in ('online', 'offline'):
        raise validation_error({'payment_mode': 'Choose online or offline'})

    # Idempotent: a second submit of an already-submitted registration returns it unchanged.
    if reg.status not in EDITABLE_STATUSES:
        return reg

    resubmission = reg.status == RegStatus.NEEDS_CHANGES
    _full_validation(reg, payment_mode)

    with transaction.atomic():
        settings_row = EventSettings.load(lock=True)             # global submit lock (reg_no + seats)
        reg = Registration.objects.select_for_update().get(pk=reg.pk)
        if reg.status not in EDITABLE_STATUSES:
            return reg
        if deadline_passed(settings_row):
            raise ApiError('registration_closed')
        if reg.marital_status != 'married':
            raise ApiError('not_eligible')
        email = reg.email.lower()
        if Registration.objects.filter(submitted_email=email).exclude(pk=reg.pk).exists():
            raise ApiError('duplicate_email')
        if (Registration.objects.filter(mobile=reg.mobile, submitted_at__isnull=False)
                .exclude(pk=reg.pk).exists()):
            raise ApiError('duplicate_mobile')

        from_status = reg.status
        reg.age = age_on(reg.dob, today_ist())
        reg.declared_at = now()
        reg.declared_ip = client_ip(request)
        reg.submitted_email = email
        reg.admin_note = None

        if resubmission:
            # Back to review; reg_no and payment are kept (assumption A-04).
            if reg.payment_status in (PaymentStatus.UNPAID, PaymentStatus.FAILED):
                reg.payment_mode = payment_mode
            reg.status = RegStatus.SUBMITTED
        else:
            if seats_used() >= settings_row.seat_limit:
                if not settings_row.waitlist_enabled:
                    raise ApiError('seats_full')
                reg.status = RegStatus.WAITLISTED
            else:
                reg.status = RegStatus.SUBMITTED
            reg.reg_no = f'{settings_row.reg_no_prefix}-{settings_row.next_reg_seq:04d}'
            settings_row.next_reg_seq += 1
            settings_row.save(update_fields=['next_reg_seq', 'updated_at'])
            reg.submitted_at = now()
            reg.payment_mode = payment_mode
            if reg.status != RegStatus.WAITLISTED and payment_mode == 'offline':
                reg.payment_status = PaymentStatus.OFFLINE_PENDING
        try:
            with transaction.atomic():
                reg.save()
        except IntegrityError:
            if Registration.objects.filter(submitted_email=email).exclude(pk=reg.pk).exists():
                raise ApiError('duplicate_email')
            raise
        if (not resubmission and reg.status != RegStatus.WAITLISTED
                and reg.payment_status == PaymentStatus.OFFLINE_PENDING):
            from payments.services import create_offline_payment
            create_offline_payment(reg, settings_row)
        add_history(reg, from_status, reg.status, 'Resubmitted' if resubmission else None)
        if not resubmission:
            send_after_commit('registration_received', ['whatsapp', 'email'], registration_recipient(reg),
                              {'reg_no': reg.reg_no}, registration=reg)
    return reg


# ---------------------------------------------------------------- admin status changes

ADMIN_TARGETS = {
    RegStatus.PAYMENT_VERIFIED, RegStatus.UNDER_REVIEW, RegStatus.SHORTLISTED,
    RegStatus.NOT_SELECTED, RegStatus.NEEDS_CHANGES, RegStatus.SUBMITTED,
}
STATUS_TEMPLATE = {
    RegStatus.SHORTLISTED: 'shortlisted',
    RegStatus.NEEDS_CHANGES: 'needs_changes',
    RegStatus.NOT_SELECTED: 'not_selected',
}


def change_status(reg_id, status: str, note: str, admin, request=None) -> Registration:
    """Admin status change. Raises ApiError when the change is not allowed."""
    from audit.services import record

    if status not in ADMIN_TARGETS:
        raise validation_error({'status': 'Choose a valid status'})
    if status == RegStatus.NEEDS_CHANGES and not (note or '').strip():
        raise validation_error({'note': 'Tell the contestant what to change'})
    with transaction.atomic():
        reg = Registration.objects.select_for_update().filter(pk=reg_id).first()
        if reg is None:
            raise ApiError('not_found')
        if reg.status == RegStatus.DRAFT:
            raise ApiError('conflict', 'This registration has not been submitted yet')
        if status == RegStatus.PAYMENT_VERIFIED and reg.payment_status != PaymentStatus.SUCCESS:
            raise ApiError('conflict', 'The payment is not complete yet')
        before = reg.status
        reg.status = status
        if status == RegStatus.NEEDS_CHANGES:
            reg.admin_note = note.strip()
        if status == RegStatus.SHORTLISTED:
            reg.shortlisted_at = reg.shortlisted_at or now()
            if not reg.qr_token:
                reg.qr_token = secrets.token_urlsafe(32)
        reg.save()
        add_history(reg, before, status, note, admin)
        record(request, 'registration.status', 'registration', reg.id,
               f'{reg.reg_no or reg.full_name}: {before} -> {status}',
               before={'status': before}, after={'status': status, 'note': note})
        template = STATUS_TEMPLATE.get(status)
        if template:
            send_after_commit(template, ['whatsapp', 'email'], registration_recipient(reg),
                              {'reg_no': reg.reg_no or '', 'note': note or ''}, registration=reg)
            if status == RegStatus.SHORTLISTED:
                send_after_commit('finale_pass', ['whatsapp'], registration_recipient(reg),
                                  {'reg_no': reg.reg_no or ''}, registration=reg)
    return reg
