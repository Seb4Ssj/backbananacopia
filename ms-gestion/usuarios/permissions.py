from rest_framework.permissions import BasePermission


def obtener_perfil(user):
    """Devuelve el Usuario (perfil de dominio) asociado al usuario autenticado, o None."""
    if not user or not user.is_authenticated:
        return None
    return getattr(user, 'perfil', None)


class EsAdmin(BasePermission):
    """Solo administradores activos (o superusuarios de Django, para el arranque inicial)."""
    message = 'Solo un administrador puede realizar esta acción.'

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.is_superuser:
            return True
        perfil = obtener_perfil(user)
        return bool(perfil and perfil.es_admin_activo)

