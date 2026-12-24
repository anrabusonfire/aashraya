from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import JsonResponse
from rest_framework.views import exception_handler as drf_handler
from rest_framework.exceptions import ValidationError
from rest_framework.authentication import SessionAuthentication

def exception_handler(exc, context):
    if isinstance(exc,DjangoValidationError):
        exc=ValidationError(getattr(exc,'message_dict',None) or exc.messages)
    return drf_handler(exc,context)

class ExplicitCSRF(SessionAuthentication):
    def authenticate(self,request):
        if request.method not in ('GET','HEAD','OPTIONS'):
            self.enforce_csrf(request)
        return super().authenticate(request)

class HeadersMiddleware:
    def __init__(self,get_response): self.get_response=get_response
    def __call__(self,request):
        response=self.get_response(request)
        response['Referrer-Policy']='strict-origin-when-cross-origin'
        response['Content-Security-Policy']="default-src 'self'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
        response['Cache-Control']='no-store' if request.path.startswith('/api/') else 'no-cache'
        return response
