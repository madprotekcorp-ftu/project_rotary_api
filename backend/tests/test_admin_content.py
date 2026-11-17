from audit.models import AuditLog

from .conftest import contestant_client, fill_registration, pay_with_mock_bank


def _submitted(mobile, email):
    _, c = contestant_client(mobile)
    fill_registration(c, email=email)
    reg = c.post('/api/v1/me/registration/submit', {}, format='json').json()
    return c, reg


def test_dashboard_list_detail_bulk_notes_export(admin_client):
    c1, r1 = _submitted('9000000101', 'r1@example.com')
    pay_with_mock_bank(c1)
    _submitted('9000000102', 'r2@example.com')

    stats = admin_client.get('/api/v1/admin/stats').json()
    assert set(stats) == {'total', 'submitted', 'contestant_revenue_paise', 'per_day'}     # exactly these (A29)
    assert stats['submitted'] == 2 and stats['contestant_revenue_paise'] == 999900
    assert stats['per_day'][-1]['count'] == 2

    page = admin_client.get('/api/v1/admin/registrations?payment_status=success&page_size=1').json()
    assert page['total'] == 1 and page['page_size'] == 1 and page['items'][0]['reg_no'] == r1['reg_no']
    assert page['items'][0]['photo_url'].startswith('http')
    assert admin_client.get('/api/v1/admin/registrations?q=r2@').json()['total'] == 1
    assert admin_client.get('/api/v1/admin/registrations?page=99').json()['items'] == []

    detail = admin_client.get(f"/api/v1/admin/registrations/{r1['id']}").json()
    assert detail['payments'][0]['status'] == 'success' and 'history' not in detail
    assert set(detail['payments'][0]) == {'id', 'order_id', 'registration', 'status', 'amount_paise', 'gst_paise',
                                          'refunded_paise', 'bank_txn_id', 'created_at', 'paid_at'}
    file_id = detail['files'][0]['id']
    assert admin_client.get(f'/api/v1/admin/files/{file_id}').json()['url'].startswith('http')

    # Admins cannot change a registration's status any more (spec 12).
    assert admin_client.post(f"/api/v1/admin/registrations/{r1['id']}/status", {'status': 'submitted'},
                             format='json').status_code == 404
    assert admin_client.post('/api/v1/admin/registrations/bulk-status', {'ids': [r2_id(admin_client)]},
                             format='json').status_code == 404
    note = admin_client.post(f"/api/v1/admin/registrations/{r1['id']}/notes", {'text': 'Called her'}, format='json')
    assert note.status_code == 201 and note.json()['author']['name']
    export = admin_client.get('/api/v1/admin/registrations/export?format=csv')
    assert export.status_code == 200 and 'RCA27-0001' in export.content.decode('utf-8-sig')
    assert 'payment_mode' not in export.content.decode('utf-8-sig')
    assert AuditLog.objects.filter(action='registration.note').count() == 1
    assert admin_client.get('/api/v1/admin/audit-log?action=registration').json()['total'] >= 1


def r2_id(admin_client):
    return admin_client.get('/api/v1/admin/registrations?q=r2@').json()['items'][0]['id']


def test_content_publish_feeds_public_site(admin_client, api):
    event = {'name': 'Mrs. Hosur 2027', 'tagline': 'Grace', 'finale_at': '2027-01-24T18:00:00+05:30',
             'finale_ends_at': None, 'venue': {'name': 'Hotel Hills', 'city': 'Hosur', 'address': '',
                                               'map_embed_url': 'https://maps.example/e',
                                               'directions_url': 'https://maps.example/d'},
             'organiser': 'Rotary', 'whatsapp': '919876543210',
             'socials': {'instagram': 'https://instagram.com/x', 'facebook': None, 'youtube': None},
             'contacts': [{'id': 'c1', 'name': 'Asha', 'phone': '9876543210', 'email': None}]}
    r = admin_client.put('/api/v1/admin/content/event', {'data': event, 'publish': False}, format='json')
    assert r.status_code == 200 and r.json()['status'] == 'draft'
    assert api.get('/api/v1/public/site').json()['event']['finale_at'] is None     # drafts are not public
    r = admin_client.put('/api/v1/admin/content/event', {'data': event, 'publish': True}, format='json')
    assert r.json()['status'] == 'published'
    site = api.get('/api/v1/public/site').json()
    assert site['event']['venue']['name'] == 'Hotel Hills' and site['registration']['fee_paise'] == 999900
    bad = {**event, 'whatsapp': '9876543210'}
    assert admin_client.put('/api/v1/admin/content/event', {'data': bad, 'publish': True},
                            format='json').status_code == 422

    assert api.get('/api/v1/public/pages/rules').status_code == 404
    admin_client.put('/api/v1/admin/content/page:rules', {'data': {'title': 'Rules', 'body_markdown': '# Hi'},
                                                          'publish': True}, format='json')
    assert api.get('/api/v1/public/pages/rules').json() == {'title': 'Rules', 'body_markdown': '# Hi'}

    assert api.post('/api/v1/public/sponsor-enquiries', {'name': 'Ravi', 'company': 'ACME', 'phone': '9876543210',
                                                         'email': 'r@acme.com', 'message': ''},
                    format='json').status_code == 201
    enquiry = admin_client.get('/api/v1/admin/sponsor-enquiries').json()[0]
    assert admin_client.patch(f"/api/v1/admin/sponsor-enquiries/{enquiry['id']}", {'follow_up_status': 'contacted'},
                              format='json').json()['follow_up_status'] == 'contacted'


def session_body(title, **extra):
    return {'title': title, 'mode': 'online', 'starts_at': '2026-12-05T10:00:00+05:30', 'ends_at': None,
            'venue': 'ignored', 'meeting_link': 'https://meet.example/x', 'mentor': 'Coach', 'is_published': True,
            **extra}


def test_sessions_and_announcements(admin_client):
    c, reg = _submitted('9000000201', 's@example.com')
    _, draft = contestant_client('9000000202')
    draft.get('/api/v1/me/registration')
    ids = []
    for title in ('Walk training', 'Stage presence', 'Interview', 'Talent', 'Rehearsal'):
        r = admin_client.post('/api/v1/admin/sessions', session_body(title), format='json')
        assert r.status_code == 201 and r.json()['venue'] is None
        ids.append(r.json()['id'])
    assert [s['number'] for s in admin_client.get('/api/v1/admin/sessions').json()] == [1, 2, 3, 4, 5]
    assert 'present_registration_ids' not in admin_client.get('/api/v1/admin/sessions').json()[0]
    mine = c.get('/api/v1/me/sessions').json()[0]
    assert mine['meeting_link'] == 'https://meet.example/x' and 'attended' not in mine   # submitted contestant
    assert draft.get('/api/v1/me/sessions').json()[0]['meeting_link'] is None             # draft: no link
    assert admin_client.delete(f'/api/v1/admin/sessions/{ids[1]}').status_code == 204
    after = admin_client.get('/api/v1/admin/sessions').json()
    assert [(s['number'], s['title']) for s in after] == [(1, 'Walk training'), (2, 'Interview'), (3, 'Talent'),
                                                         (4, 'Rehearsal')]       # numbers closed up
    assert admin_client.put(f'/api/v1/admin/sessions/{ids[0]}/attendance', {}, format='json').status_code == 404
    assert admin_client.post(f'/api/v1/admin/sessions/{ids[0]}/notify', {}, format='json').status_code == 404

    admin_client.post('/api/v1/admin/announcements', {'title': 'All', 'body': 'Hello', 'audience_filter': {},
                                                      'publish': True}, format='json')
    admin_client.post('/api/v1/admin/announcements', {'title': 'Draft', 'body': 'x', 'audience_filter': {},
                                                      'publish': False}, format='json')
    admin_client.post('/api/v1/admin/announcements', {'title': 'Waitlist only', 'body': 'x',
                                                      'audience_filter': {'status': 'waitlisted'},
                                                      'publish': True}, format='json')
    assert [a['title'] for a in c.get('/api/v1/me/announcements').json()] == ['All']
    r = admin_client.post('/api/v1/admin/announcements', {'title': 'Old', 'body': 'x',
                                                          'audience_filter': {'status': 'shortlisted'},
                                                          'publish': True}, format='json')
    assert r.status_code == 422 and 'audience_filter' in r.json()['error']['fields']

    # The messaging module is gone (spec 12).
    assert admin_client.get('/api/v1/admin/messages').status_code == 404
    assert admin_client.post('/api/v1/admin/messages', {}, format='json').status_code == 404
    assert admin_client.get('/api/v1/admin/message-templates').status_code == 404


def test_settings_and_coupons(admin_client):
    body = admin_client.get('/api/v1/admin/settings').json()
    assert body['fee_paise'] == 999900 and body['reg_no_prefix'] == 'RCA27'
    body.update({'gst_percent': 18, 'seat_limit': 60, 'coupons': [
        {'code': 'ANGELS10', 'discount_percent': 10, 'discount_paise': None, 'max_uses': 20, 'used': 99,
         'valid_until': None}]})
    r = admin_client.put('/api/v1/admin/settings', body, format='json')
    assert r.status_code == 200 and r.json()['coupons'][0]['used'] == 0       # `used` is never taken from input
    _, c = contestant_client()
    fill_registration(c)
    c.post('/api/v1/me/registration/submit', {}, format='json')
    order = c.post('/api/v1/payments/orders', format='json').json()
    assert order['amount_paise'] == 999900 + 179982                           # GST added on top (assumption A-02)
