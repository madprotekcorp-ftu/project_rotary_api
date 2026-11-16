import io
from datetime import timedelta

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.test import APIClient

from accounts import tokens
from accounts.models import AdminUser, Contestant, SubjectType
from api.utils import now
from events.models import EventSettings
from messaging.services import seed_templates
from tickets.services import seed_categories

INTRO = ' '.join(['word'] * 120)


@pytest.fixture(autouse=True)
def _env(settings, tmp_path, db, monkeypatch):
    # Tests run inside one wrapping transaction, so after-commit messages are executed immediately.
    from django.db import transaction
    monkeypatch.setattr(transaction, 'on_commit', lambda fn, using=None, robust=False: fn())
    settings.THROTTLING_ENABLED = False
    settings.PRIVATE_MEDIA_ROOT = tmp_path / 'private'
    settings.MEDIA_ROOT = tmp_path / 'media'
    settings.MAILERS = {'default': {'BACKEND': 'django.core.mail.backends.locmem.EmailBackend'}}
    settings.DEBUG = True
    cache.clear()
    EventSettings.load()
    seed_categories()
    seed_templates()


@pytest.fixture
def api():
    return APIClient()


def client_for(subject_type, subject_id, role=None):
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f'Bearer {tokens.issue_access(subject_type, subject_id, role)}')
    return c


def make_admin(role='super_admin', email=None):
    email = email or f'{role}@example.com'
    return AdminUser.objects.create_user(email=email, name=role.title(), role=role, password='S3cure-passw0rd!')


@pytest.fixture
def admin_client():
    admin = make_admin('super_admin')
    return client_for(SubjectType.ADMIN, admin.id, admin.role)


def contestant_client(mobile='9876543210'):
    contestant, _ = Contestant.objects.get_or_create(mobile=mobile)
    return contestant, client_for(SubjectType.CONTESTANT, contestant.id)


def jpeg_bytes(with_exif=False, size=(2400, 1200)):
    image = Image.new('RGB', size, (200, 100, 50))
    out = io.BytesIO()
    if with_exif:
        exif = Image.Exif()
        exif[0x010F] = 'TestCamera'   # Make
        image.save(out, format='JPEG', exif=exif.tobytes())
    else:
        image.save(out, format='JPEG')
    return out.getvalue()


def upload(name='photo.jpg', data=None, content_type='image/jpeg'):
    return SimpleUploadedFile(name, data if data is not None else jpeg_bytes(), content_type=content_type)


def fill_registration(client, email='asha@example.com', married=True):
    r = client.get('/api/v1/me/registration')
    assert r.status_code == 200, r.content
    r = client.patch('/api/v1/me/registration', {
        'full_name': 'Asha Kumar', 'dob': '1990-05-14', 'marital_status': 'married' if married else 'unmarried',
        'occupation': 'Teacher', 'city': 'Hosur', 'address': 'Main road', 'whatsapp': '9876543210',
        'email': email, 'step': 3}, format='json')
    assert r.status_code == 200, r.content
    r = client.patch('/api/v1/me/registration', {
        'education': 'MA', 'profession': 'Teacher', 'hobbies': 'Music', 'talents': 'Dance',
        'pageant_before': False, 'awards': '', 'instagram': '@asha.k', 'intro': INTRO, 'step': 4}, format='json')
    assert r.status_code == 200, r.content
    assert r.json()['instagram'] == 'asha.k'
    for _ in range(2):
        assert client.post('/api/v1/me/registration/files', {'kind': 'photo', 'file': upload()},
                           format='multipart').status_code == 201
    assert client.post('/api/v1/me/registration/files', {'kind': 'id_proof', 'file': upload('id.jpg')},
                       format='multipart').status_code == 201
    r = client.patch('/api/v1/me/registration', {'id_proof_type': 'aadhaar', 'step': 5}, format='json')
    assert r.status_code == 200
    decls = {k: True for k in ['decl_info_correct', 'decl_rules', 'decl_rehearsals', 'decl_media_consent',
                               'decl_no_guarantee', 'decl_terms']}
    r = client.patch('/api/v1/me/registration', {**decls, 'step': 6}, format='json')
    assert r.status_code == 200


def pay_with_mock_bank(client, outcome='success'):
    """Create the order, then act as the mock bank page (which sends the signed callback)."""
    r = client.post('/api/v1/payments/orders', format='json')
    assert r.status_code == 200, r.content
    order_id = r.json()['order_id']
    page = APIClient().post(f'/api/v1/payments/mock/{order_id}', {'outcome': outcome})
    assert page.status_code == 302
    return order_id


def set_deadline(delta_minutes):
    s = EventSettings.load()
    s.registration_deadline = now() + timedelta(minutes=delta_minutes)
    s.save()
