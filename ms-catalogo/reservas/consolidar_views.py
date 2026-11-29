import hmac

from django.conf import settings
from rest_framework.response import Response
from rest_framework.views import APIView

from .consolidar import (
    ReservaNoEncontradaError,
    ReservaNoVigenteError,
    StockFisicoInsuficienteError,
    consolidar_orden,
)


class ConsolidarInventarioView(APIView):
    """POST /api/v1/inventario/consolidar/  {orden_id}  (interno, entre microservicios)

    200: consolidado (o ya lo estaba)
    403: token de servicio invalido
    404: no existe reserva para la orden
    409: reserva vencida/liberada o sin stock fisico -> revision manual
    """

    authentication_classes = []
    permission_classes = []

    def post(self, request):
        esperado = settings.SERVICE_TOKEN
        recibido = request.headers.get('X-Service-Token', '')
        if not esperado or not hmac.compare_digest(esperado, recibido):
            return Response({'error': 'Token de servicio invalido.'}, status=403)

        orden_id = request.data.get('orden_id')
        if not orden_id:
            return Response({'error': 'orden_id es obligatorio.'}, status=400)

        try:
            resultado = consolidar_orden(orden_id)
        except ReservaNoEncontradaError as exc:
            return Response({'error': str(exc)}, status=404)
        except (ReservaNoVigenteError, StockFisicoInsuficienteError) as exc:
            return Response({'error': str(exc)}, status=409)
        return Response(resultado, status=200)