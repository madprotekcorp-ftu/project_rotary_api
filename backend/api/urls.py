"""All /api/v1 routes, exactly as the shared contract names them (no trailing slashes).

Literal routes are declared before parameterised ones (e.g. /export before /{id}).
"""

from django.urls import path

from accounts import views as accounts
from attendance import views as attendance
from audit import views as audit
from content import views as content
from events import views as events
from messaging import views as messaging
from payments import views as payments
from registrations import views as registrations
from tickets import views as tickets

from . import views

urlpatterns = [
    # Public
    path('public/site', content.PublicSiteView.as_view()),
    path('public/pages/<slug:slug>', content.PublicPageView.as_view()),
    path('public/sponsor-enquiries', content.SponsorEnquiryCreateView.as_view()),
    path('public/ticket-categories', tickets.PublicCategoriesView.as_view()),

    # Contestant auth
    path('auth/otp/send', accounts.OtpSendView.as_view()),
    path('auth/otp/verify', accounts.OtpVerifyView.as_view()),
    path('auth/refresh', accounts.ContestantRefreshView.as_view()),
    path('auth/logout', accounts.ContestantLogoutView.as_view()),

    # Contestant area
    path('me/registration', registrations.MyRegistrationView.as_view()),
    path('me/registration/files', registrations.MyFilesView.as_view()),
    path('me/registration/files/<uuid:file_id>', registrations.MyFileDetailView.as_view()),
    path('me/registration/submit', registrations.SubmitView.as_view()),
    path('me/receipt.pdf', payments.ReceiptView.as_view()),
    path('me/epass.pdf', registrations.EpassView.as_view()),
    path('me/sessions', attendance.MySessionsView.as_view()),
    path('me/announcements', content.MyAnnouncementsView.as_view()),
    path('me/tickets', tickets.MyTicketsView.as_view()),
    path('me/tickets/<uuid:ticket_id>.pdf', tickets.TicketPdfView.as_view()),

    # Payments
    path('payments/orders', payments.CreateOrderView.as_view()),
    path('payments/orders/<str:order_id>', payments.OrderStatusView.as_view()),
    path('payments/callback/<slug:gateway>', payments.callback_view),
    path('payments/return/<slug:gateway>', payments.return_view),        # browser comes back from the bank
    path('payments/mock/<str:order_id>', payments.mock_bank_page),   # development only (DEBUG + mock gateway)

    # Audience passes (buyer)
    path('tickets/orders', tickets.CreateTicketOrderView.as_view()),
    path('tickets/orders/<uuid:order_id>', tickets.TicketOrderStatusView.as_view()),

    # Admin auth
    path('admin/auth/login', accounts.AdminLoginView.as_view()),
    path('admin/auth/refresh', accounts.AdminRefreshView.as_view()),
    path('admin/auth/logout', accounts.AdminLogoutView.as_view()),
    path('admin/auth/change-password', accounts.AdminChangePasswordView.as_view()),
    path('admin/me', accounts.AdminMeView.as_view()),

    # Admin: contestants
    path('admin/stats', registrations.AdminStatsView.as_view()),
    path('admin/registrations', registrations.AdminRegistrationsView.as_view()),
    path('admin/registrations/export', registrations.AdminRegistrationsExportView.as_view()),
    path('admin/registrations/bulk-status', registrations.AdminBulkStatusView.as_view()),
    path('admin/registrations/<uuid:id>', registrations.AdminRegistrationDetailView.as_view()),
    path('admin/registrations/<uuid:id>/status', registrations.AdminStatusView.as_view()),
    path('admin/registrations/<uuid:id>/notes', registrations.AdminNotesView.as_view()),
    path('admin/files/<uuid:file_id>', registrations.AdminFileView.as_view()),

    # Admin: payments
    path('admin/payments', payments.AdminPaymentsView.as_view()),
    path('admin/payments/<uuid:id>/verify', payments.AdminVerifyView.as_view()),
    path('admin/payments/<uuid:id>/refund', payments.AdminRefundView.as_view()),

    # Admin: sessions and attendance
    path('admin/sessions', events.AdminSessionsView.as_view()),
    path('admin/sessions/<uuid:id>', events.AdminSessionDetailView.as_view()),
    path('admin/sessions/<uuid:id>/attendance', attendance.AttendanceView.as_view()),
    path('admin/sessions/<uuid:id>/notify', events.AdminSessionNotifyView.as_view()),

    # Admin: messaging
    path('admin/message-templates', messaging.TemplatesView.as_view()),
    path('admin/messages', messaging.MessagesView.as_view()),

    # Admin: check-in
    path('admin/checkin/scan', attendance.CheckinScanView.as_view()),
    path('admin/checkin/stats', attendance.CheckinStatsView.as_view()),

    # Admin: content, sponsors, announcements
    path('admin/content/images', content.ContentImageView.as_view()),
    path('admin/content/<str:key>', content.AdminContentView.as_view()),
    path('admin/sponsors', content.AdminSponsorsView.as_view()),
    path('admin/sponsors/<uuid:id>', content.AdminSponsorDetailView.as_view()),
    path('admin/sponsor-enquiries', content.AdminEnquiriesView.as_view()),
    path('admin/sponsor-enquiries/<uuid:id>', content.AdminEnquiryDetailView.as_view()),
    path('admin/announcements', content.AdminAnnouncementsView.as_view()),
    path('admin/announcements/<uuid:id>', content.AdminAnnouncementDetailView.as_view()),

    # Admin: settings, users, audit
    path('admin/settings', events.AdminSettingsView.as_view()),
    path('admin/users', accounts.AdminUsersView.as_view()),
    path('admin/users/<uuid:id>', accounts.AdminUserDetailView.as_view()),
    path('admin/audit-log', audit.AuditLogView.as_view()),

    # Admin: audience passes
    path('admin/tickets/stats', tickets.AdminTicketStatsView.as_view()),
    path('admin/tickets/complimentary', tickets.AdminComplimentaryView.as_view()),
    path('admin/tickets/<uuid:ticket_id>/cancel', tickets.AdminTicketCancelView.as_view()),
    path('admin/ticket-categories', tickets.AdminCategoriesView.as_view()),
    path('admin/ticket-categories/<uuid:id>', tickets.AdminCategoryDetailView.as_view()),
    path('admin/ticket-orders', tickets.AdminOrdersView.as_view()),
    path('admin/ticket-orders/export', tickets.AdminOrdersExportView.as_view()),
    path('admin/ticket-orders/<uuid:id>', tickets.AdminOrderDetailView.as_view()),
    path('admin/ticket-orders/<uuid:id>/resend', tickets.AdminOrderResendView.as_view()),
    path('admin/ticket-orders/<uuid:id>/refund', tickets.AdminOrderRefundView.as_view()),

    # Private files via signed URL
    path('files/s/<str:token>', views.signed_file),
]
