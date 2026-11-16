from django.conf import settings
from django.db import models

from api.models import BaseModel

CONTENT_KEYS = [
    'event', 'hero', 'about', 'prizes', 'eligibility', 'guests', 'faqs', 'gallery',
    'page:rules', 'page:terms', 'page:privacy', 'page:refund-policy',
]


class SiteContent(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    data = models.JSONField(null=True, blank=True)          # published copy (null = never published)
    draft_data = models.JSONField(null=True, blank=True)    # unpublished edits
    status = models.CharField(max_length=10, default='draft')
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'site_content'


class SponsorTier(models.TextChoices):
    TITLE = 'title', 'Title'
    GOLD = 'gold', 'Gold'
    SILVER = 'silver', 'Silver'
    PARTNER = 'partner', 'Partner'


class Sponsor(BaseModel):
    name = models.CharField(max_length=160)
    tier = models.CharField(max_length=10, choices=SponsorTier.choices)
    logo_url = models.CharField(max_length=500)
    link = models.CharField(max_length=500, null=True, blank=True)
    sort_order = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'sponsors'
        indexes = [models.Index(fields=['is_active', 'tier', 'sort_order'], name='sponsor_active_idx')]


class FollowUpStatus(models.TextChoices):
    NEW = 'new', 'New'
    CONTACTED = 'contacted', 'Contacted'
    CONVERTED = 'converted', 'Converted'
    CLOSED = 'closed', 'Closed'


class SponsorEnquiry(BaseModel):
    name = models.CharField(max_length=120)
    company = models.CharField(max_length=160)
    phone = models.CharField(max_length=10)
    email = models.EmailField(max_length=254)
    message = models.TextField(blank=True)
    follow_up_status = models.CharField(max_length=12, choices=FollowUpStatus.choices, default=FollowUpStatus.NEW)

    class Meta:
        db_table = 'sponsor_enquiries'
        indexes = [models.Index(fields=['follow_up_status', 'created_at'], name='enquiry_status_idx')]


class Announcement(BaseModel):
    title = models.CharField(max_length=200)
    body = models.TextField()
    audience_filter = models.JSONField(default=dict, blank=True)  # {} = everyone submitted, {"status": "..."}
    published_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name='+')

    class Meta:
        db_table = 'announcements'
        indexes = [models.Index(fields=['published_at'], name='announcement_pub_idx')]
