"""OpenAPI generation for plain APIViews: every endpoint is listed with a JSON object body.

The field-level contract lives in the shared API contract document; /docs is the live list of endpoints.
"""

from drf_spectacular.extensions import OpenApiAuthenticationExtension
from drf_spectacular.openapi import AutoSchema
from drf_spectacular.types import OpenApiTypes


class JWTAuthScheme(OpenApiAuthenticationExtension):
    target_class = 'accounts.authentication.JWTAuthentication'
    name = 'BearerJWT'

    def get_security_definition(self, auto_schema):
        return {'type': 'http', 'scheme': 'bearer', 'bearerFormat': 'JWT'}


class ContractAutoSchema(AutoSchema):
    def get_request_serializer(self):
        if self.method in ('GET', 'DELETE', 'HEAD', 'OPTIONS'):
            return None
        return OpenApiTypes.OBJECT

    def get_response_serializers(self):
        return OpenApiTypes.OBJECT

    def get_tags(self):
        parts = [p for p in self.path.split('/') if p and p not in ('api', 'v1')]
        if not parts:
            return ['api']
        return [f'{parts[0]}/{parts[1]}' if parts[0] in ('admin', 'me') and len(parts) > 1 else parts[0]]
