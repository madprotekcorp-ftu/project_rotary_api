"""Role checks. Contestant and admin tokens never cross over."""

from rest_framework.permissions import BasePermission

SA = 'super_admin'
A = 'admin'
V = 'viewer'
C = 'checkin'


def _is_admin(request):
    return bool(request.auth) and request.auth.get('type') == 'admin'


class IsContestant(BasePermission):
    def has_permission(self, request, view):
        return bool(request.auth) and request.auth.get('type') == 'contestant'


class IsAnyAdmin(BasePermission):
    def has_permission(self, request, view):
        return _is_admin(request)


def roles(*allowed):
    """Permission class allowing only admins whose current role is in `allowed`."""

    class _AdminRoles(BasePermission):
        def has_permission(self, request, view):
            return _is_admin(request) and request.user.role in allowed

    _AdminRoles.__name__ = 'AdminRoles_' + '_'.join(allowed)
    return _AdminRoles


def method_roles(read, write):
    """Different roles for safe (GET/HEAD) and unsafe methods on the same view."""

    class _MethodRoles(BasePermission):
        def has_permission(self, request, view):
            if not _is_admin(request):
                return False
            allowed = read if request.method in ('GET', 'HEAD', 'OPTIONS') else write
            return request.user.role in allowed

    return _MethodRoles


SA_ONLY = roles(SA)
SA_A = roles(SA, A)
SA_A_V = roles(SA, A, V)
SA_A_C = roles(SA, A, C)
