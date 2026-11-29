from datetime import datetime, timezone

from bson import ObjectId

from config.mongo import get_mongo_database


class ReservaNoEncontradaError(Exception):
    pass


class ReservaNoVigenteError(Exception):
    """La reserva vencio o fue liberada: el pago llego tarde."""


class StockFisicoInsuficienteError(Exception):
    pass


def _filtro_producto(identificador):
    """El producto puede identificarse por SKU (campo sku o _id de texto) o por ObjectId."""
    opciones = [{'sku': identificador}, {'_id': identificador}]
    if ObjectId.is_valid(str(identificador)):
        opciones.append({'_id': ObjectId(str(identificador))})
    return {'$or': opciones}


def consolidar_orden(orden_id):
    """Consume la reserva de la orden y descuenta stock.fisico. Idempotente.

    Devuelve {'estado': 'CONSUMIDA', 'ya_consolidada': bool}.
    """
    db = get_mongo_database()
    orden_id = str(orden_id)
    ahora = datetime.now(timezone.utc)

    reserva = db.reservas_stock.find_one({'orden_id': orden_id})
    if reserva is None:
        raise ReservaNoEncontradaError(f'No hay reserva para la orden {orden_id}.')
    if reserva['estado'] == 'CONSUMIDA':
        return {'estado': 'CONSUMIDA', 'ya_consolidada': True}

    with db.client.start_session() as sesion:
        with sesion.start_transaction():
            # Solo una llamada concurrente logra pasar de ACTIVA a CONSUMIDA.
            res = db.reservas_stock.update_one(
                {'orden_id': orden_id, 'estado': 'ACTIVA', 'expira_en': {'$gt': ahora}},
                {'$set': {'estado': 'CONSUMIDA', 'consumida_en': ahora}},
                session=sesion)
            if res.modified_count != 1:
                actual = db.reservas_stock.find_one({'orden_id': orden_id}, session=sesion)
                if actual and actual['estado'] == 'CONSUMIDA':
                    return {'estado': 'CONSUMIDA', 'ya_consolidada': True}
                raise ReservaNoVigenteError(
                    f'La reserva de la orden {orden_id} vencio o fue liberada.')

            for item in reserva['items']:
                cantidad = int(item['cantidad'])
                filtro = _filtro_producto(item['producto_id'])
                filtro['stock.fisico'] = {'$gte': cantidad}
                desc = db.productos.update_one(
                    filtro, {'$inc': {'stock.fisico': -cantidad}}, session=sesion)
                if desc.modified_count != 1:
                    # Al lanzar, la transaccion se revierte completa.
                    raise StockFisicoInsuficienteError(
                        f'Stock fisico insuficiente o producto inexistente: {item["producto_id"]}')

    return {'estado': 'CONSUMIDA', 'ya_consolidada': False}