"""Consolidacion de inventario al confirmarse un pago (HU-15).

POST /api/v1/inventario/consolidar/
Descuenta stock.fisico y stock.reservado de cada producto de la orden.
Es idempotente: llamarlo dos veces con la misma orden no descuenta dos veces.
Solo acepta llamadas de otro microservicio (cabecera X-Service-Token).
"""
import hmac
from datetime import datetime, timezone

from django.conf import settings
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from pymongo.errors import DuplicateKeyError
from rest_framework import serializers, status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from db import get_client, get_db


# ------------------------------------------------------------------ permiso
class EsServicioInterno(BasePermission):
    """Valida el token compartido entre microservicios."""
    message = 'Solo un microservicio autorizado puede usar este endpoint.'

    def has_permission(self, request, view):
        esperado = getattr(settings, 'SERVICE_TOKEN', '')
        recibido = request.headers.get('X-Service-Token', '')
        if not esperado:  # sin token configurado, se bloquea todo
            return False
        return hmac.compare_digest(recibido.encode(), esperado.encode())


# -------------------------------------------------------------- serializers
class ItemConsolidarSerializer(serializers.Serializer):
    sku = serializers.CharField()
    cantidad = serializers.IntegerField(min_value=1)


class ConsolidarSerializer(serializers.Serializer):
    orden_id = serializers.CharField(max_length=64)
    items = ItemConsolidarSerializer(many=True, allow_empty=False)


# ----------------------------------------------------------------- servicio
class StockInsuficiente(Exception):
    def __init__(self, sku):
        super().__init__(sku)
        self.sku = sku


_indice_listo = False


def _asegurar_indice(db):
    """El indice unico sobre orden_id es lo que garantiza la idempotencia."""
    global _indice_listo
    if not _indice_listo:
        db['consolidaciones'].create_index('orden_id', unique=True)
        _indice_listo = True


def consolidar_inventario(orden_id: str, items: list):
    """Devuelve (resultado, error). Todo o nada: si un producto falla, no se descuenta ninguno."""
    db = get_db()
    _asegurar_indice(db)

    # Une lineas repetidas del mismo SKU
    cantidades = {}
    for it in items:
        cantidades[it['sku']] = cantidades.get(it['sku'], 0) + int(it['cantidad'])

    ahora = datetime.now(timezone.utc)

    def _transaccion(session):
        # Si la orden ya se consolido, esto lanza DuplicateKeyError y no se toca el stock
        db['consolidaciones'].insert_one({
            'orden_id': orden_id,
            'items': [{'sku': s, 'cantidad': c} for s, c in cantidades.items()],
            'creada_en': ahora,
        }, session=session)

        for sku, cant in cantidades.items():
            r = db['productos'].update_one(
                {'sku': sku,
                 'stock.fisico': {'$gte': cant},
                 'stock.reservado': {'$gte': cant}},
                {'$inc': {'stock.fisico': -cant, 'stock.reservado': -cant, 'version': 1},
                 '$set': {'actualizado_en': ahora}},
                session=session)
            if r.matched_count != 1:
                raise StockInsuficiente(sku)

    try:
        with get_client().start_session() as session:
            session.with_transaction(_transaccion)
    except DuplicateKeyError:
        return {'consolidada': True, 'repetida': True}, None
    except StockInsuficiente as exc:
        return None, (f'Stock fisico o reservado insuficiente para {exc.sku}. '
                      f'No se descuento nada.')
    return {'consolidada': True, 'repetida': False}, None


# --------------------------------------------------------------------- vista
@extend_schema(
    operation_id='inventario_consolidar',
    summary='Consolidar inventario de una orden pagada (uso interno)',
    description=('Descuenta stock fisico y reservado de los productos de la orden. '
                 'Idempotente por orden_id. Requiere cabecera X-Service-Token.'),
    request=ConsolidarSerializer,
    responses={201: OpenApiTypes.OBJECT, 200: OpenApiTypes.OBJECT,
               400: OpenApiTypes.OBJECT, 403: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
)
@api_view(['POST'])
@authentication_classes([])
@permission_classes([EsServicioInterno])
def inventario_consolidar(request):
    serializer = ConsolidarSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    data = serializer.validated_data
    resultado, error = consolidar_inventario(data['orden_id'], data['items'])
    if error:
        return Response({'error': error}, status=status.HTTP_409_CONFLICT)

    codigo = status.HTTP_200_OK if resultado['repetida'] else status.HTTP_201_CREATED
    return Response(resultado, status=codigo)
