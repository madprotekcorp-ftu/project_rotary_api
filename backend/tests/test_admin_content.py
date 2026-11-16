from audit.models import AuditLog

from .conftest import contestant_client, fill_registration, pay_with_mock_bank


def _submitted(mobile, email):
    _, c = contestant_client(mobile)
    fill_registration(c, email=email)
    reg = c.post('/api/v1/me/registration/submit', {'payment_mode': 'online'}, format='json').json()
    return c, reg


def test_dashboard_list_detail_bulk_notes_export(admin_client):
    c1, r1 = _submitted('9000000101', 'r1@example.com')
    pay_with_mock_bank(c1)
    _submitted('9000000102', 'r2@example.com')

    stats = admin_client.get('/api/v1/admin/stats').json()
    assert stats['submitted'] == 2 and stats['paid'] == 1 and stats['revenue_paise'] == 999900
    assert stats['per_day'][-1]['count'] == 2

    page = admin_client.get('/api/v1/admin/registrations?payment_status=success&page_size=1').json()
    assert page['total'] == 1 and page['page_size'] == 1 and page['items'][0]['reg_no'] == r1['reg_no']
    assert page['items'][0]['photo_url'].startswith('http')
    assert admin_client.get('/api/v1/admin/registrations?q=r2@').json()['total'] == 1
    assert admin_client.get('/api/v1/admin/registrations?page=99').json()['items'] == []

    detail = admin_client.get(f"/api/v1/admin/registrations/{r1['id']}").json()
    assert detail['payments'][0]['status'] == 'success' and detail['history'][0]['to_status'] == 'submitted'
    file_id = detail['files'][0]['id']
    assert admin_client.get(f'/api/v1/admin/files/{file_id}').json()['url'].startswith('http')

    r = admin_client.post('/api/v1/admin/registrations/bulk-status',
                          {'ids': [r1['id'], r2_id(admin_client)], 'status': 'payment_verified', 'note': ''},
                          format='json')
    assert r.json() == {'updated': 1}            # the unpaid one is skipped
    note = admin_client.post(f"/api/v1/admin/registrations/{r1['id']}/notes", {'text': 'Called her'}, format='json')
    assert note.status_code == 201 and note.json()['author']['name']
    export = admin_client.get('/api/v1/admin/registrations/export?format=csv')
    assert export.status_code == 200 and 'RCA27-0001' in export.content.decode('utf-8-sig')
    assert AuditLog.objects.filter(action='registration.status').count() == 1
    assert admin_client.get('/api/v1/admin/audit-log?action=registration').json()['total'] >= 2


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


def test_sessions_attendance_and_announcements(admin_client):
    c, reg = _submitted('9000000201', 's@example.com')
    pay_with_mock_bank(c)
    admin_client.post(f"/api/v1/admin/registrations/{reg['id']}/status", {'status': 'shortlisted', 'note': ''},
                      format='json')
    r = admin_client.post('/api/v1/admin/sessions', {'title': 'Walk training', 'mode': 'online',
                                                     'starts_at': '2026-12-05T10:00:00+05:30', 'ends_at': None,
                                                     'venue': 'ignored', 'meeting_link': 'https://meet.example/x',
                                                     'mentor': 'Coach', 'is_published': True}, format='json')
    assert r.status_code == 201 and r.json()['number'] == 1 and r.json()['venue'] is None
    sid = r.json()['id']
    assert admin_client.put(f'/api/v1/admin/sessions/{sid}/attendance', {'present_registration_ids': [reg['id']]},
                            format='json').json() == {'present_count': 1}
    assert admin_client.get('/api/v1/admin/sessions').json()[0]['present_registration_ids'] == [reg['id']]
    mine = c.get('/api/v1/me/sessions').json()[0]
    assert mine['attended'] is True and mine['meeting_link'] == 'https://meet.example/x'
    assert admin_client.delete(f'/api/v1/admin/sessions/{sid}').status_code == 409     # has attendance
    assert admin_client.post(f'/api/v1/admin/sessions/{sid}/notify', {'channels': ['whatsapp']},
                             format='json').json() == {'queued': 1}

    admin_client.post('/api/v1/admin/announcements', {'title': 'All', 'body': 'Hello', 'audience_filter': {},
                                                      'publish': True}, format='json')
    admin_client.post('/api/v1/admin/announcements', {'title': 'Draft', 'body': 'x', 'audience_filter': {},
                                                      'publish': False}, format='json')
    admin_client.post('/api/v1/admin/announcements', {'title': 'Waitlist only', 'body': 'x',
                                                      'audience_filter': {'status': 'waitlisted'},
                                                      'publish': True}, format='json')
    assert [a['title'] for a in c.get('/api/v1/me/announcements').json()] == ['All']

    msg = admin_client.post('/api/v1/admin/messages', {'audience': {'filters': {'status': 'shortlisted'}},
                                                       'template_key': 'general', 'channels': ['whatsapp', 'email'],
                                                       'variables': {'message': 'See you soon'}}, format='json')
    assert msg.json() == {'queued': 2}
    log = admin_client.get('/api/v1/admin/messages').json()
    assert log['total'] >= 2 and log['items'][0]['status'] == 'sent'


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
    c.post('/api/v1/me/registration/submit', {'payment_mode': 'online'}, format='json')
    order = c.post('/api/v1/payments/orders', format='json').json()
    assert order['amount_paise'] == 999900 + 179982                           # GST added on top (assumption A-02)
