"""PDF and QR generation (ReportLab; the engine choice PD-08 stays swappable here)."""

import io
from typing import Iterable

import qrcode
from reportlab.lib.pagesizes import A5, A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas


def qr_png(data: str) -> bytes:
    image = qrcode.make(data, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=2)
    out = io.BytesIO()
    image.save(out, format='PNG')
    return out.getvalue()


def _draw_page(pdf, size, title, lines, subtitle='', qr_data=None, photo=None, footer=''):
    width, height = size
    margin = 18 * mm
    y = height - margin

    pdf.setFillColorRGB(0.12, 0.31, 0.55)
    pdf.setFont('Helvetica-Bold', 18)
    pdf.drawString(margin, y, 'Mrs. Hosur 2027')
    y -= 9 * mm
    pdf.setFillColorRGB(0, 0, 0)
    pdf.setFont('Helvetica-Bold', 14)
    pdf.drawString(margin, y, title)
    if subtitle:
        y -= 6 * mm
        pdf.setFont('Helvetica', 10)
        pdf.drawString(margin, y, subtitle)
    y -= 10 * mm

    right_block = 0
    if photo:
        try:
            pdf.drawImage(ImageReader(io.BytesIO(photo)), width - margin - 35 * mm, y - 40 * mm,
                          width=35 * mm, height=40 * mm, preserveAspectRatio=True, mask='auto')
            right_block = 40 * mm
        except Exception:  # noqa: BLE001 - a broken photo must not block the document
            pass

    for label, value in lines:
        pdf.setFont('Helvetica-Bold', 10)
        pdf.drawString(margin, y, f'{label}:')
        pdf.setFont('Helvetica', 10)
        pdf.drawString(margin + 45 * mm, y, str(value) if value is not None else '-')
        y -= 7 * mm

    if qr_data:
        y = min(y, height - margin - 20 * mm - right_block) - 5 * mm
        size_qr = 45 * mm
        pdf.drawImage(ImageReader(io.BytesIO(qr_png(qr_data))), margin, y - size_qr, width=size_qr, height=size_qr)
        pdf.setFont('Helvetica', 8)
        pdf.drawString(margin, y - size_qr - 5 * mm, 'Show this QR code at the entrance.')

    if footer:
        pdf.setFont('Helvetica', 8)
        pdf.drawString(margin, margin, footer)
    pdf.showPage()


def build_pdf(
    title: str,
    lines: Iterable[tuple[str, str]],
    *,
    subtitle: str = '',
    qr_data: str | None = None,
    photo: bytes | None = None,
    footer: str = '',
    size=A4,
) -> bytes:
    """A simple, clean one-page document: heading, label/value rows, optional photo and QR."""
    return build_pdf_pages([dict(title=title, lines=lines, subtitle=subtitle, qr_data=qr_data, photo=photo,
                                 footer=footer)], size=size)


def build_pdf_pages(pages: list[dict], size=A4) -> bytes:
    """Several pages in one PDF (e.g. one page per audience pass). Each dict takes build_pdf's arguments."""
    out = io.BytesIO()
    pdf = canvas.Canvas(out, pagesize=size)
    for page in pages:
        _draw_page(pdf, size, **page)
    pdf.save()
    return out.getvalue()


__all__ = ['build_pdf', 'build_pdf_pages', 'qr_png', 'A4', 'A5']
