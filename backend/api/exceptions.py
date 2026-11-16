"""Contract error envelope: {"error": {"code", "message", "fields"}}."""

import logging

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from rest_framework import exceptions as drf_exceptions
from rest_framework.response import Response

logger = logging.getLogger('mrs_hosur')

# HTTP status per error code (CC-04).
CODE_STATUS = {
    'validation_error': 422,
    'unauthorized': 401,
    'forbidden': 403,
    'not_found': 404,
    'registration_closed': 409,
    'seats_full': 409,
    'duplicate_mobile': 409,
    'duplicate_email': 409,
    'not_eligible': 409,
    'otp_invalid': 400,
    'otp_expired': 400,
    'rate_limited': 429,
    'payment_failed': 409,
    'sold_out': 409,
    'exceeds_max_per_order': 409,
    'sale_closed': 409,
    'hold_expired': 409,
    'ticket_used': 409,
    'ticket_cancelled': 409,
    'conflict': 409,
    'server_error': 500,
}

DEFAULT_MESSAGES = {
    'validation_error': 'Please check the highlighted fields',
    'unauthorized': 'Please log in again',
    'forbidden': 'You do not have access to this action',
    'not_found': 'Not found',
    'registration_closed': 'Registrations are closed',
    'seats_full': 'All seats are taken',
    'duplicate_mobile': 'This mobile number is already registered',
    'duplicate_email': 'This email is already registered',
    'not_eligible': 'This title is for married women only',
    'otp_invalid': 'The OTP is incorrect',
    'otp_expired': 'The OTP has expired. Please request a new one',
    'rate_limited': 'Too many requests. Please try again later',
    'payment_failed': 'The payment could not be started. Please try again',
    'sold_out': 'Not enough passes left in this category',
    'exceeds_max_per_order': 'You cannot book that many passes in one order',
    'sale_closed': 'Passes in this category are not on sale',
    'hold_expired': 'Your booking expired. Please try again',
    'ticket_used': 'This pass has already been used',
    'ticket_cancelled': 'This pass has been cancelled',
    'conflict': 'This action cannot be completed',
    'server_error': 'Something went wrong. Please try again',
}


class ApiError(drf_exceptions.APIException):
    """Domain error with a contract error code."""

    def __init__(self, code, message=None, fields=None, status=None):
        self.code = code
        self.message = message or DEFAULT_MESSAGES.get(code, code)
        self.fields = fields or {}
        self.status_code = status or CODE_STATUS.get(code, 400)
        super().__init__(detail=self.message, code=code)


def validation_error(fields, message=None):
    return ApiError('validation_error', message=message, fields=fields)


def _flatten(detail, prefix=''):
    """Turn DRF error details into {"a.b": "first message"}."""
    out = {}
    if isinstance(detail, dict):
        for key, value in detail.items():
            out.update(_flatten(value, f'{prefix}.{key}' if prefix else str(key)))
        return out
    if isinstance(detail, (list, tuple)):
        if not detail:
            return out
        if all(not isinstance(item, (dict, list, tuple)) for item in detail):
            out[prefix or 'non_field_errors'] = str(detail[0])
            return out
        for index, item in enumerate(detail):
            if item:
                out.update(_flatten(item, f'{prefix}.{index}' if prefix else str(index)))
        return out
    out[prefix or 'non_field_errors'] = str(detail)
    return out


def envelope(code, message, status, fields=None, headers=None):
    return Response(
        {'error': {'code': code, 'message': message, 'fields': fields or {}}},
        status=status,
        headers=headers,
    )


def contract_exception_handler(exc, context):
    if isinstance(exc, ApiError):
        return envelope(exc.code, exc.message, exc.status_code, exc.fields)
    if isinstance(exc, drf_exceptions.ValidationError):
        detail = exc.detail
        if isinstance(detail, (list, tuple)) and detail and not isinstance(detail[0], (dict, list)):
            return envelope('validation_error', str(detail[0]), 422)
        return envelope('validation_error', DEFAULT_MESSAGES['validation_error'], 422, _flatten(detail))
    if isinstance(exc, (drf_exceptions.NotAuthenticated, drf_exceptions.AuthenticationFailed)):
        return envelope('unauthorized', DEFAULT_MESSAGES['unauthorized'], 401)
    if isinstance(exc, (drf_exceptions.PermissionDenied, DjangoPermissionDenied)):
        return envelope('forbidden', DEFAULT_MESSAGES['forbidden'], 403)
    if isinstance(exc, (drf_exceptions.NotFound, Http404)):
        return envelope('not_found', DEFAULT_MESSAGES['not_found'], 404)
    if isinstance(exc, drf_exceptions.Throttled):
        wait = int(exc.wait or 1)
        return envelope(
            'rate_limited',
            f'Too many requests. Please try again in {wait} seconds',
            429,
            headers={'Retry-After': str(wait)},
        )
    if isinstance(exc, drf_exceptions.MethodNotAllowed):
        return envelope('not_found', 'This method is not supported here', 405)
    if isinstance(exc, (drf_exceptions.ParseError, drf_exceptions.UnsupportedMediaType)):
        return envelope('validation_error', 'The request body could not be read', 400)
    if isinstance(exc, drf_exceptions.APIException):
        return envelope('server_error', str(exc.detail), exc.status_code)
    logger.exception('Unhandled API error', exc_info=exc)
    return envelope('server_error', DEFAULT_MESSAGES['server_error'], 500)
