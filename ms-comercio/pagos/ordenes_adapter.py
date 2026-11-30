"""Capa de acceso a ordenes.

ORDENES_SIMULADAS=1 -> datos simulados (SIM-001), para pruebas sin orden real.
ORDENES_SIMULADAS=0 -> lee la Orden real de la app comercio.

Contrato que el resto del codigo espera de una orden (dict):
    id, estado, moneda, total, usuario_id, cliente_email,
    items=[{sku, nombre, cantidad, precio}]
"""
import copy
import os
from decimal import ROUND_HALF_UP, Decimal

SIMULADO = os.getenv('ORDENES_SIMULADAS', '0') == '1'

# 2 x Microcontrolador ESP32 (6500 c/u) = 13000 CLP
_ORDENES_SIM = {
    'SIM-001': {
        'id': 'SIM-001',
        'estado': 'PENDIENTE_PAGO',
        'moneda': 'CLP',
        'total': 13000,
        'usuario_id': None,
        'cliente_email': 'cliente@test.cl',
        'items': [
            {'sku': 'ROB-ESP-032', 'nombre': 'Microcontrolador ESP32', 'cantidad': 2, 'precio': 6500},
        ],
    },
}

_ESTADOS = {'PENDIENTE': 'PENDIENTE_PAGO', 'PAGADA': 'PAGADA', 'CANCELADA': 'CANCELADA'}


def _clp(valor):
    """Webpay necesita un entero en CLP."""
    return int(Decimal(valor).to_integral_value(rounding=ROUND_HALF_UP))


def _orden_real(orden_id):
    from comercio.models import Orden
    try:
        pk = int(orden_id)
    except (TypeError, ValueError):
        return None
    return Orden.objects.prefetch_related('detalles').filter(pk=pk).first()


def obtener_orden(orden_id):
    if SIMULADO:
        orden = _ORDENES_SIM.get(str(orden_id))
        return copy.deepcopy(orden) if orden else None

    from .models import Pago
    orden = _orden_real(orden_id)
    if orden is None:
        return None
    # La Orden solo guarda usuario_id: el correo se guarda en Pago al iniciar el pago.
    pago = Pago.objects.filter(orden_id=str(orden.pk)).first()
    return {
        'id': str(orden.pk),
        'estado': _ESTADOS.get(orden.estado, orden.estado),
        'moneda': 'CLP',
        'total': _clp(orden.total),
        'usuario_id': orden.usuario_id,
        'cliente_email': pago.cliente_email if pago else '',
        'items': [
            {
                'sku': d.producto_id,
                'nombre': d.nombre_producto,
                'cantidad': d.cantidad,
                'precio': _clp(d.precio_unitario),
            }
            for d in orden.detalles.all()
        ],
    }


def marcar_pagada(orden_id, detalle_pago):
    if SIMULADO:
        _ORDENES_SIM[str(orden_id)]['estado'] = 'PAGADA'
        return
    from comercio.models import Orden
    Orden.objects.filter(pk=int(orden_id), estado=Orden.Estado.PENDIENTE).update(
        estado=Orden.Estado.PAGADA)