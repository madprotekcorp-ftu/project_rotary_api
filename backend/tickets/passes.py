"""Audience pass PDFs (spec section 9): one page per pass with category, order no, buyer name and QR(code)."""

from api.pdf import build_pdf_pages
from content.services import event_data
from registrations.epass import finale_text, venue_text

from .models import TicketStatus


def _page(ticket, order, event):
    return dict(
        title=f'{ticket.category.name} pass',
        lines=[('Event', event.get('name') or 'Mrs. Hosur 2027'), ('Date', finale_text(event)),
               ('Venue', venue_text(event)), ('Category', ticket.category.name),
               ('Name', order.buyer_name), ('Order number', order.order_no)],
        qr_data=ticket.code,
        footer='One person per pass. The QR code works once at the entrance.',
    )


def pass_pdf(ticket) -> bytes:
    return build_pdf_pages([_page(ticket, ticket.order, event_data())])


def order_passes_pdf(order) -> bytes:
    """Every valid pass of the order in one PDF (sent by WhatsApp and email)."""
    event = event_data()
    tickets = order.tickets.select_related('category').filter(status=TicketStatus.VALID).order_by('created_at')
    return build_pdf_pages([_page(t, order, event) for t in tickets])
