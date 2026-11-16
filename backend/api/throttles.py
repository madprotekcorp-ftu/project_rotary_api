"""Rate limits (backend spec): OTP per mobile and per IP, admin login, public POSTs."""

import re

from django.conf import settings
from rest_framework.throttling import SimpleRateThrottle

from .utils import client_ip

_RATE = re.compile(r'^(\d+)/(\d*)([smhd])')
_UNITS = {'s': 1, 'm': 60, 'h': 3600, 'd': 86400}


class ContractThrottle(SimpleRateThrottle):
    """SimpleRateThrottle that understands rates such as '1/30s' and can be disabled in tests."""

    def parse_rate(self, rate):
        if rate is None:
            return (None, None)
        match = _RATE.match(rate)
        if not match:
            return super().parse_rate(rate)
        count, multiplier, unit = match.groups()
        return int(count), int(multiplier or 1) * _UNITS[unit]

    def allow_request(self, request, view):
        if not getattr(settings, 'THROTTLING_ENABLED', True):
            return True
        return super().allow_request(request, view)


class _ByIp(ContractThrottle):
    def get_cache_key(self, request, view):
        return self.cache_format % {'scope': self.scope, 'ident': client_ip(request)}


class _ByMobile(ContractThrottle):
    def get_cache_key(self, request, view):
        mobile = str(request.data.get('mobile', '')).strip() if hasattr(request, 'data') else ''
        if not mobile:
            return None
        return self.cache_format % {'scope': self.scope, 'ident': mobile}


class OtpSendMobileBurst(_ByMobile):
    scope = 'otp_send_mobile_burst'


class OtpSendMobileHour(_ByMobile):
    scope = 'otp_send_mobile_hour'


class OtpSendIpBurst(_ByIp):
    scope = 'otp_send_ip_burst'


class OtpSendIpHour(_ByIp):
    scope = 'otp_send_ip_hour'


class OtpVerifyIp(_ByIp):
    scope = 'otp_verify_ip'


class AdminLoginIp(_ByIp):
    scope = 'admin_login_ip'


class PublicPostIp(_ByIp):
    scope = 'public_post_ip'


OTP_SEND_THROTTLES = [OtpSendMobileBurst, OtpSendMobileHour, OtpSendIpBurst, OtpSendIpHour]
