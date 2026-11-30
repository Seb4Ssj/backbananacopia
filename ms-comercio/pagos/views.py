import logging
from urllib.parse import urlencode

from django.conf import settings
from django.db import transaction
from django.shortcuts import redirect
from rest_framework.exceptions import APIException, NotFound, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from payment_service import PaymentService

from . import ordenes_adapter, servicios
from .models import Pago

log = logging.getLogger(__name__)


class Conflicto(APIException):
    status_code = 409
    default_detail = 'La orden no admite esta operacion.'
    default_code = 'conflict'


class IniciarPagoView(APIView):
    """POST /api/v1/pagos/iniciar/  {orden_id, cliente_email}  ->  {url, token}  (HU-13)"""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        orden = ordenes_adapter.obtener_orden(request.data.get('orden_id'))
        if not orden:
            raise NotFound('Orden no encontrada.')
        if orden['estado'] != 'PENDIENTE_PAGO':
            raise Conflicto('La orden no esta pendiente de pago.')
        if orden['moneda'] != 'CLP':
            raise ValidationError({'moneda': 'Webpay Plus solo opera en CLP.'})

        r = PaymentService.iniciar_webpay(orden['id'], str(request.user.id), orden['total'])
        email = (request.data.get('cliente_email') or getattr(request.user, 'email', '') or '').strip()
        Pago.objects.update_or_create(
            orden_id=str(orden['id']),
            defaults={'token': r['token'], 'monto': orden['total'], 'moneda': 'CLP',
                      'estado': Pago.Estado.INICIADO, 'detalle': None,
                      'cliente_email': email})
        return Response({'url': r['url_pago'], 'token': r['token']})


class RetornoWebpayView(APIView):
    """Webpay devuelve aqui al usuario (GET o POST). Valida con la pasarela y redirige al front."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return self._manejar(request.GET)

    def post(self, request):
        return self._manejar(request.POST)

    @staticmethod
    def _volver(estado, orden_id=None):
        params = {'estado': estado}
        if orden_id:
            params['orden'] = orden_id
        return redirect(f'{settings.FRONTEND_URL}/pago/resultado?{urlencode(params)}')

    def _manejar(self, data):
        token = data.get('token_ws')

        # Sin token_ws el usuario anulo o la sesion expiro (Webpay manda TBK_TOKEN).
        if not token:
            tbk = data.get('TBK_TOKEN')
            if tbk:
                Pago.objects.filter(token=tbk, estado=Pago.Estado.INICIADO).update(
                    estado=Pago.Estado.ANULADO)
            return self._volver('cancelado', data.get('TBK_ORDEN_COMPRA'))

        if not Pago.objects.filter(token=token).exists():
            return self._volver('error')

        with transaction.atomic():
            pago = Pago.objects.select_for_update().get(token=token)
            # commit() solo puede llamarse una vez por token: si ya se resolvio, no repetir.
            if pago.estado == Pago.Estado.INICIADO:
                try:
                    resp = PaymentService.confirmar_webpay(token)
                except Exception:  # noqa: BLE001
                    log.exception('commit Webpay fallo para %s', pago.orden_id)
                    return self._volver('error', pago.orden_id)
                ok, motivo = PaymentService.validar_webpay(resp, pago.orden_id, pago.monto)
                pago.detalle = resp
                pago.estado = Pago.Estado.CONFIRMADO if ok else Pago.Estado.RECHAZADO
                pago.save()
                if ok:
                    ordenes_adapter.marcar_pagada(pago.orden_id, resp)
                else:
                    log.info('pago %s rechazado: %s', pago.orden_id, motivo)

        if pago.estado == Pago.Estado.CONFIRMADO:
            servicios.completar_postpago(pago)  # idempotente
            return self._volver('ok', pago.orden_id)
        return self._volver('rechazado', pago.orden_id)


class ResumenView(APIView):
    """GET /api/v1/pagos/resumen/<orden_id>/  ->  datos reales para Resumen.jsx (HU-15)"""

    permission_classes = [IsAuthenticated]

    def get(self, request, orden_id):
        orden = ordenes_adapter.obtener_orden(orden_id)
        pago = Pago.objects.filter(orden_id=str(orden_id)).first()
        if not orden or not pago:
            raise NotFound('Orden no encontrada.')
        d = pago.detalle or {}
        return Response({
            'orden_id': orden['id'],
            'estado_orden': orden['estado'],
            'estado_pago': pago.estado,
            'total': orden['total'],
            'moneda': orden['moneda'],
            'items': orden['items'],
            'autorizacion': d.get('authorization_code'),
            'tarjeta_ultimos4': (d.get('card_detail') or {}).get('card_number'),
            'fecha_pago': d.get('transaction_date'),
        })