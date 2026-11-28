from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .services import calcular_carrito_desde_items, fusionar_carrito_usuario


def _extraer_usuario_id(request) -> str:
    user = request.user
    raw_id = getattr(user, 'id', None) or getattr(user, 'user_id', None) or getattr(user, 'pk', None)
    if raw_id is None and isinstance(getattr(user, 'payload', None), dict):
        raw_id = user.payload.get('user_id') or user.payload.get('id')
    if not raw_id:
        raise PermissionError('No se pudo identificar al usuario autenticado.')
    return str(raw_id)


class CalcularCarritoView(APIView):
    """POST /api/v1/carrito/calcular/"""
    permission_classes = [AllowAny]

    def post(self, request):
        items = request.data.get('items', [])
        resultado = calcular_carrito_desde_items(items)
        return Response(resultado, status=status.HTTP_200_OK)


class FusionarCarritoView(APIView):
    """POST /api/v1/carrito/fusionar/"""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            usuario_id = _extraer_usuario_id(request)
        except PermissionError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_403_FORBIDDEN)

        items_anonimos = request.data.get('items', [])
        resultado = fusionar_carrito_usuario(usuario_id=usuario_id, items_anonimos_raw=items_anonimos)
        return Response(resultado, status=status.HTTP_200_OK)