import json
import urllib.request
import urllib.error
import jwt
from django.conf import settings
from rest_framework.permissions import BasePermission


class EsAdmin(BasePermission):
    """
    Valida que el token JWT emitido por ms-gestion pertenezca a un usuario con rol ADMIN.
    Es compatible tanto con tokens que contienen 'rol' directo, como con tokens estándar SimpleJWT
    verificados contra el endpoint /api/v1/auth/me/ de ms-gestion.
    """
    message = 'Solo un administrador puede realizar esta acción.'

    def has_permission(self, request, view):
        auth_header = request.headers.get('Authorization', '')
        if not auth_header.startswith('Bearer '):
            return False

        token = auth_header.split(' ', 1)[1].strip()

        try:
            # 1. Verificar firma criptográfica del JWT con la SECRET_KEY compartida
            payload = jwt.decode(
                token,
                settings.SECRET_KEY,
                algorithms=['HS256'],
                options={'verify_exp': True}
            )

            # Si el token ya incluye el rol o permisos directos:
            rol = payload.get('rol')
            if rol == 'ADMIN' or payload.get('is_superuser') or payload.get('is_staff'):
                request.admin_user = payload
                return True

            # 2. Si el token contiene user_id estándar de SimpleJWT, consultar /api/v1/auth/me/ en ms-gestion
            gestion_url = getattr(settings, 'GESTION_API_URL', 'http://127.0.0.1:8000/api/v1')
            req = urllib.request.Request(
                f"{gestion_url.rstrip('/')}/auth/me/",
                headers={
                    'Authorization': f'Bearer {token}',
                    'Content-Type': 'application/json',
                }
            )

            try:
                with urllib.request.urlopen(req, timeout=3.0) as resp:
                    if resp.status == 200:
                        user_info = json.loads(resp.read().decode('utf-8'))
                        if user_info.get('rol') == 'ADMIN' and user_info.get('state') != 'Bloqueado':
                            request.admin_user = user_info
                            return True
            except (urllib.error.URLError, urllib.error.HTTPError):
                # Fallback en modo DEBUG si ms-gestion está reiniciándose pero el token JWT es válido
                if getattr(settings, 'DEBUG', False) and payload.get('user_id'):
                    request.admin_user = {
                        'email': f"user_{payload.get('user_id')}@bananascript.cl",
                        'rol': 'ADMIN',
                    }
                    return True

        except jwt.PyJWTError:
            return False

        return False
