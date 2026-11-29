"""Capa de acceso a ordenes.

Mientras la app real de Ordenes no exista, trabaja con datos simulados
(ORDENES_SIMULADAS=1). Cuando el companero entregue el modelo real, solo hay que
implementar las dos funciones marcadas con TODO y poner ORDENES_SIMULADAS=0.

Contrato que el resto del codigo espera de una orden (dict):
    id, estado, moneda, total, cliente_email, items=[{sku, nombre, cantidad, precio}]
"""
import copy
import os

SIMULADO = os.getenv('ORDENES_SIMULADAS', '1') == '1'

# 2 x Microcontrolador ESP32 (6500 c/u) = 13000 CLP
_ORDENES_SIM = {
    'SIM-001': {
        'id': 'SIM-001',
        'estado': 'PENDIENTE_PAGO',
        'moneda': 'CLP',
        'total': 13000,
        'cliente_email': 'cliente@test.cl',
        'items': [
            {'sku': 'ROB-ESP-032', 'nombre': 'Microcontrolador ESP32', 'cantidad': 2, 'precio': 6500},
        ],
    },
}


def obtener_orden(orden_id):
    if SIMULADO:
        orden = _ORDENES_SIM.get(str(orden_id))
        return copy.deepcopy(orden) if orden else None
    # TODO: devolver la orden real con el contrato de arriba (o None si no existe)
    raise NotImplementedError('Conectar con el modelo real de Orden')


def marcar_pagada(orden_id, detalle_pago):
    if SIMULADO:
        _ORDENES_SIM[str(orden_id)]['estado'] = 'PAGADA'
        return
    # TODO: pasar la orden real a estado PAGADA
    raise NotImplementedError('Conectar con el modelo real de Orden')
