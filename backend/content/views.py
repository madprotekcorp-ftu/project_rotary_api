from django.db import transaction
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import SA_A, IsContestant
from api import storage
from api.exceptions import ApiError, validation_error
from api.throttles import PublicPostIp
from api.uploads import read_upload
from api.utils import now
from api.validators import is_email, is_http_url, is_mobile
from audit.services import record
from events.models import EventSettings, Session
from registrations.models import RegStatus, Registration

from . import services
from .models import CONTENT_KEYS, Announcement, FollowUpStatus, SiteContent, Sponsor, SponsorEnquiry, SponsorTier

PAGE_SLUGS = {'rules', 'terms', 'privacy', 'refund-policy'}


# ---------------------------------------------------------------- public

def public_session_out(s):
    return {'id': str(s.id), 'number': s.number, 'title': s.title, 'starts_at': s.starts_at, 'ends_at': s.ends_at,
            'mode': s.mode, 'venue': s.venue, 'mentor': s.mentor}


def sponsor_out(s, admin=False):
    out = {'id': str(s.id), 'name': s.name, 'tier': s.tier, 'logo_url': s.logo_url, 'link': s.link,
           'sort_order': s.sort_order}
    if admin:
        out['is_active'] = s.is_active
    return out


def registration_block():
    from registrations.services import deadline_passed, seats_used

    settings_row = EventSettings.load()
    seats_left = max(0, settings_row.seat_limit - seats_used())
    is_open = not deadline_passed(settings_row)
    return {
        'is_open': is_open,
        'deadline': settings_row.registration_deadline,
        'seats_total': settings_row.seat_limit,
        'seats_left': seats_left,
        'waitlist_open': bool(is_open and settings_row.waitlist_enabled and seats_left <= 0),
        'fee_paise': settings_row.fee_paise,
        'gst_percent': float(settings_row.gst_percent),
    }


class PublicSiteView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        tier_order = {t: i for i, t in enumerate(SponsorTier.values)}
        sponsors = sorted(Sponsor.objects.filter(is_active=True), key=lambda s: (tier_order[s.tier], s.sort_order))
        return Response({
            'event': services.event_data(),
            'registration': registration_block(),
            'sections': {key: services.published(key) for key in ('hero', 'about', 'prizes', 'eligibility')},
            'sessions': [public_session_out(s) for s in Session.objects.filter(is_published=True).order_by('number')],
            'guests': (services.published('guests') or {}).get('items', []),
            'sponsors': [sponsor_out(s) for s in sponsors],
            'gallery': (services.published('gallery') or {}).get('items', []),
            'faqs': (services.published('faqs') or {}).get('items', []),
        })


class PublicPageView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request, slug):
        data = services.published(f'page:{slug}') if slug in PAGE_SLUGS else None
        if not data:
            raise ApiError('not_found', "This page isn't published yet")
        return Response({'title': data.get('title', ''), 'body_markdown': data.get('body_markdown', '')})


class SponsorEnquiryCreateView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [PublicPostIp]

    def post(self, request):
        d = request.data
        name, company = str(d.get('name', '')).strip(), str(d.get('company', '')).strip()
        phone, email = str(d.get('phone', '')).strip(), str(d.get('email', '')).strip().lower()
        message = str(d.get('message') or '').strip()
        fields = {}
        if len(name) < 2:
            fields['name'] = 'Enter your name'
        if len(company) < 2:
            fields['company'] = 'Enter your company'
        if not is_mobile(phone):
            fields['phone'] = 'Enter a valid 10-digit mobile number'
        if not is_email(email):
            fields['email'] = 'Enter a valid email'
        if len(message) > 1000:
            fields['message'] = 'Must be at most 1000 characters'
        if fields:
            raise validation_error(fields)
        SponsorEnquiry.objects.create(name=name[:120], company=company[:160], phone=phone, email=email,
                                      message=message)
        return Response({'ok': True}, status=201)


# ---------------------------------------------------------------- admin content

class AdminContentView(APIView):
    permission_classes = [SA_A]

    def get(self, request, key):
        if key not in CONTENT_KEYS:
            raise ApiError('not_found')
        return Response(services.content_out(SiteContent.objects.filter(key=key).first(), key))

    def put(self, request, key):
        if key not in CONTENT_KEYS:
            raise ApiError('not_found')
        publish = request.data.get('publish')
        if not isinstance(publish, bool):
            raise validation_error({'publish': 'Must be true or false'})
        with transaction.atomic():
            row, before = services.save(key, request.data.get('data'), publish, request.user)
            record(request, 'content.publish' if publish else 'content.save_draft', 'site_content', key,
                   f"{'Published' if publish else 'Saved draft of'} {key}", before=before,
                   after={'data': row.data, 'draft_data': row.draft_data})
        return Response(services.content_out(row, key))


class ContentImageView(APIView):
    permission_classes = [SA_A]

    def post(self, request):
        data, ext, _ = read_upload(request.FILES.get('file'), 'public_image')
        url = storage.save_public('site', data, ext)
        record(request, 'content.image_upload', 'content_image', '', 'Uploaded a site image', after={'url': url})
        return Response({'url': url}, status=201)


# ---------------------------------------------------------------- sponsors and enquiries

def _sponsor_fields(d):
    fields = {}
    name = str(d.get('name', '')).strip()
    tier = d.get('tier')
    logo = str(d.get('logo_url') or '').strip()
    link = d.get('link') or None
    if len(name) < 2:
        fields['name'] = 'Enter the sponsor name'
    if tier not in SponsorTier.values:
        fields['tier'] = 'Choose a tier'
    if not is_http_url(logo):
        fields['logo_url'] = 'Upload a logo'
    if link and not is_http_url(link):
        fields['link'] = 'Links must start with http:// or https://'
    try:
        sort_order = int(d.get('sort_order') or 0)
    except (TypeError, ValueError):
        fields['sort_order'] = 'Must be a number'
        sort_order = 0
    is_active = d.get('is_active', True)
    if not isinstance(is_active, bool):
        fields['is_active'] = 'Must be true or false'
    if fields:
        raise validation_error(fields)
    return {'name': name[:160], 'tier': tier, 'logo_url': logo, 'link': link, 'sort_order': sort_order,
            'is_active': is_active}


class AdminSponsorsView(APIView):
    permission_classes = [SA_A]

    def get(self, request):
        return Response([sponsor_out(s, True) for s in Sponsor.objects.order_by('tier', 'sort_order', 'name')])

    def post(self, request):
        sponsor = Sponsor.objects.create(**_sponsor_fields(request.data))
        record(request, 'sponsor.create', 'sponsor', sponsor.id, f'Added sponsor {sponsor.name}')
        return Response(sponsor_out(sponsor, True), status=201)


class AdminSponsorDetailView(APIView):
    permission_classes = [SA_A]

    def _get(self, id):
        sponsor = Sponsor.objects.filter(pk=id).first()
        if sponsor is None:
            raise ApiError('not_found')
        return sponsor

    def put(self, request, id):
        sponsor = self._get(id)
        before = sponsor_out(sponsor, True)
        for key, value in _sponsor_fields(request.data).items():
            setattr(sponsor, key, value)
        sponsor.save()
        record(request, 'sponsor.update', 'sponsor', sponsor.id, f'Updated sponsor {sponsor.name}',
               before=before, after=sponsor_out(sponsor, True))
        return Response(sponsor_out(sponsor, True))

    def delete(self, request, id):
        sponsor = self._get(id)
        record(request, 'sponsor.delete', 'sponsor', sponsor.id, f'Removed sponsor {sponsor.name}',
               before=sponsor_out(sponsor, True))
        sponsor.delete()
        return Response(status=204)


def enquiry_out(e):
    return {'id': str(e.id), 'name': e.name, 'company': e.company, 'phone': e.phone, 'email': e.email,
            'message': e.message, 'follow_up_status': e.follow_up_status, 'created_at': e.created_at}


class AdminEnquiriesView(APIView):
    permission_classes = [SA_A]

    def get(self, request):
        return Response([enquiry_out(e) for e in SponsorEnquiry.objects.order_by('-created_at')])


class AdminEnquiryDetailView(APIView):
    permission_classes = [SA_A]

    def patch(self, request, id):
        enquiry = SponsorEnquiry.objects.filter(pk=id).first()
        if enquiry is None:
            raise ApiError('not_found')
        status = request.data.get('follow_up_status')
        if status not in FollowUpStatus.values:
            raise validation_error({'follow_up_status': 'Choose a valid status'})
        before = enquiry.follow_up_status
        enquiry.follow_up_status = status
        enquiry.save(update_fields=['follow_up_status', 'updated_at'])
        record(request, 'enquiry.update', 'sponsor_enquiry', enquiry.id,
               f'{enquiry.company}: {before} -> {status}', before={'follow_up_status': before},
               after={'follow_up_status': status})
        return Response(enquiry_out(enquiry))


# ---------------------------------------------------------------- announcements (P4) and A19

def announcement_out(a):
    return {'id': str(a.id), 'title': a.title, 'body': a.body, 'audience_filter': a.audience_filter or {},
            'published_at': a.published_at, 'created_at': a.created_at}


def _announcement_fields(d):
    fields = {}
    title, body = str(d.get('title', '')).strip(), str(d.get('body', '')).strip()
    audience = d.get('audience_filter') or {}
    publish = d.get('publish', False)
    if not title:
        fields['title'] = 'Enter a title'
    elif len(title) > 200:
        fields['title'] = 'Must be at most 200 characters'
    if not body:
        fields['body'] = 'Enter the message'
    if (not isinstance(audience, dict) or set(audience) - {'status'}
            or (audience.get('status') and audience['status'] not in ('submitted', 'waitlisted'))):
        fields['audience_filter'] = 'Choose everyone, submitted or waitlisted'
    if not isinstance(publish, bool):
        fields['publish'] = 'Must be true or false'
    if fields:
        raise validation_error(fields)
    clean_audience = {'status': audience['status']} if audience.get('status') else {}
    return title, body, clean_audience, publish


class AdminAnnouncementsView(APIView):
    permission_classes = [SA_A]

    def get(self, request):
        return Response([announcement_out(a) for a in Announcement.objects.order_by('-created_at')])

    def post(self, request):
        title, body, audience, publish = _announcement_fields(request.data)
        item = Announcement.objects.create(title=title, body=body, audience_filter=audience,
                                           published_at=now() if publish else None, created_by=request.user)
        record(request, 'announcement.create', 'announcement', item.id, f'Created announcement "{title}"')
        return Response(announcement_out(item), status=201)


class AdminAnnouncementDetailView(APIView):
    permission_classes = [SA_A]

    def _get(self, id):
        item = Announcement.objects.filter(pk=id).first()
        if item is None:
            raise ApiError('not_found')
        return item

    def put(self, request, id):
        item = self._get(id)
        before = announcement_out(item)
        item.title, item.body, item.audience_filter, publish = _announcement_fields(request.data)
        if publish:
            item.published_at = item.published_at or now()
        else:
            item.published_at = None
        item.save()
        record(request, 'announcement.update', 'announcement', item.id, f'Updated announcement "{item.title}"',
               before=before, after=announcement_out(item))
        return Response(announcement_out(item))

    def delete(self, request, id):
        item = self._get(id)
        record(request, 'announcement.delete', 'announcement', item.id, f'Deleted announcement "{item.title}"',
               before=announcement_out(item))
        item.delete()
        return Response(status=204)


class MyAnnouncementsView(APIView):
    permission_classes = [IsContestant]

    def get(self, request):
        reg = Registration.objects.filter(contestant=request.user).first()
        if reg is None or reg.submitted_at is None:
            return Response([])
        items = []
        for a in Announcement.objects.filter(published_at__isnull=False).order_by('-published_at'):
            status = (a.audience_filter or {}).get('status')
            if status and status != reg.status:
                continue
            items.append({'id': str(a.id), 'title': a.title, 'body': a.body, 'created_at': a.published_at})
        return Response(items)
