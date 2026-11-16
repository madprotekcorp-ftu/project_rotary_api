"""Bearer JWT authentication for both contestants and admins."""

import jwt
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed

from .models import AdminUser, Contestant
from .tokens import decode_access


class JWTAuthentication(BaseAuthentication):
    keyword = 'Bearer'

    def authenticate(self, request):
        header = get_authorization_header(request).split()
        if not header or header[0].lower() != self.keyword.lower().encode():
            return None
        if len(header) != 2:
            raise AuthenticationFailed()
        try:
            claims = decode_access(header[1].decode())
        except (jwt.PyJWTError, UnicodeDecodeError):
            raise AuthenticationFailed()

        if claims.get('type') == 'admin':
            # Role and active status come from the database, not from the token.
            user = AdminUser.objects.filter(pk=claims['sub'], is_active=True).first()
        elif claims.get('type') == 'contestant':
            user = Contestant.objects.filter(pk=claims['sub']).first()
        else:
            user = None
        if user is None:
            raise AuthenticationFailed()
        return user, claims

    def authenticate_header(self, request):
        return self.keyword
