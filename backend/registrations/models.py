from django.conf import settings
from django.db import models

from api.models import BaseModel


class RegStatus(models.TextChoices):
    # Final scope (17 Nov 2026): no selection workflow. Older statuses were migrated to "submitted".
    DRAFT = 'draft', 'Draft'
    SUBMITTED = 'submitted', 'Submitted'
    WAITLISTED = 'waitlisted', 'Waitlisted'


class PaymentStatus(models.TextChoices):
    UNPAID = 'unpaid', 'Unpaid'
    PENDING = 'pending', 'Pending'
    SUCCESS = 'success', 'Success'
    FAILED = 'failed', 'Failed'
    REFUNDED = 'refunded', 'Refunded'


class Registration(BaseModel):
    contestant = models.OneToOneField('accounts.Contestant', on_delete=models.PROTECT, related_name='registration')
    reg_no = models.CharField(max_length=20, unique=True, null=True, blank=True)
    status = models.CharField(max_length=20, choices=RegStatus.choices, default=RegStatus.DRAFT)
    step = models.PositiveSmallIntegerField(default=2)

    full_name = models.CharField(max_length=120, blank=True)
    dob = models.DateField(null=True, blank=True)
    age = models.PositiveSmallIntegerField(null=True, blank=True)
    marital_status = models.CharField(max_length=10, blank=True)
    occupation = models.CharField(max_length=120, blank=True)
    city = models.CharField(max_length=80, blank=True)
    address = models.TextField(blank=True)
    mobile = models.CharField(max_length=10)
    whatsapp = models.CharField(max_length=10, blank=True)
    email = models.CharField(max_length=254, blank=True)
    education = models.CharField(max_length=120, blank=True)
    profession = models.CharField(max_length=120, blank=True)
    hobbies = models.TextField(blank=True)
    talents = models.TextField(blank=True)
    awards = models.TextField(blank=True)
    pageant_before = models.BooleanField(null=True, blank=True)
    instagram = models.CharField(max_length=60, blank=True)
    intro = models.TextField(blank=True)
    id_proof_type = models.CharField(max_length=10, blank=True)

    decl_info_correct = models.BooleanField(default=False)
    decl_rules = models.BooleanField(default=False)
    decl_rehearsals = models.BooleanField(default=False)
    decl_media_consent = models.BooleanField(default=False)
    decl_no_guarantee = models.BooleanField(default=False)
    decl_terms = models.BooleanField(default=False)
    declared_at = models.DateTimeField(null=True, blank=True)
    declared_ip = models.CharField(max_length=45, blank=True)

    payment_mode = models.CharField(max_length=8, blank=True)      # legacy (offline payment removed); unused
    payment_status = models.CharField(max_length=16, choices=PaymentStatus.choices, default=PaymentStatus.UNPAID)
    admin_note = models.TextField(null=True, blank=True)           # legacy ("needs changes" removed); unused
    submitted_at = models.DateTimeField(null=True, blank=True)
    shortlisted_at = models.DateTimeField(null=True, blank=True)   # legacy; unused
    pass_delivery_queued_at = models.DateTimeField(null=True, blank=True)
    checked_in_at = models.DateTimeField(null=True, blank=True)
    checked_in_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                      related_name='+')
    qr_token = models.CharField(max_length=64, unique=True, null=True, blank=True)
    # Set only while the registration is submitted: enforces "email unique among submitted" with a plain
    # unique constraint (several NULLs are allowed, so drafts never clash).
    submitted_email = models.CharField(max_length=254, unique=True, null=True, blank=True)

    class Meta:
        db_table = 'registrations'
        indexes = [
            models.Index(fields=['status', 'payment_status'], name='reg_status_idx'),
            models.Index(fields=['city'], name='reg_city_idx'),
            models.Index(fields=['submitted_at'], name='reg_submitted_idx'),
        ]


class FileKind(models.TextChoices):
    PHOTO = 'photo', 'Photo'
    ID_PROOF = 'id_proof', 'ID proof'
    PAYMENT_ACK = 'payment_ack', 'Payment acknowledgement'   # legacy rows only; uploads no longer accepted


class RegistrationFile(BaseModel):
    registration = models.ForeignKey(Registration, on_delete=models.CASCADE, related_name='files')
    kind = models.CharField(max_length=12, choices=FileKind.choices)
    storage_key = models.CharField(max_length=300)
    original_name = models.CharField(max_length=255, blank=True)
    mime = models.CharField(max_length=100)
    size_bytes = models.PositiveIntegerField()

    class Meta:
        db_table = 'registration_files'
        indexes = [models.Index(fields=['registration', 'kind'], name='regfile_kind_idx')]


class StatusHistory(BaseModel):
    registration = models.ForeignKey(Registration, on_delete=models.PROTECT, related_name='history')
    from_status = models.CharField(max_length=20, null=True, blank=True)
    to_status = models.CharField(max_length=20)
    note = models.TextField(null=True, blank=True)
    actor_admin = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name='+')

    class Meta:
        db_table = 'status_history'
        indexes = [models.Index(fields=['registration', 'created_at'], name='history_reg_idx')]


class AdminNote(BaseModel):
    registration = models.ForeignKey(Registration, on_delete=models.CASCADE, related_name='notes')
    admin = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    text = models.TextField()

    class Meta:
        db_table = 'admin_notes'
        indexes = [models.Index(fields=['registration', 'created_at'], name='note_reg_idx')]
