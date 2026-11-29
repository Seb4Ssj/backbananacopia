from datetime import datetime, timedelta, timezone
from uuid import uuid4

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from config.mongo import get_mongo_database


class StockInsuficienteError(Exception):
    pass


class ReservaConcurrenteError(StockInsuficienteError):
    pass


class ReservaDuplicadaError(Exception):
    pass


CAMPO_BLOQUEO_RESERVA = "bloqueo_reserva"
DURACION_BLOQUEO = timedelta(minutes=5)


def _mongo_id(producto_id):
    if ObjectId.is_valid(producto_id):
        return ObjectId(producto_id)
    return producto_id


def _stock_reservado(database, producto_id, ahora):
    identificadores = [producto_id]
    identificador_mongo = _mongo_id(producto_id)
    if identificador_mongo not in identificadores:
        identificadores.append(identificador_mongo)

    pipeline = [
        {
            "$match": {
                "estado": "ACTIVA",
                "expira_en": {"$gt": ahora},
            }
        },
        {"$unwind": "$items"},
        {"$match": {"items.producto_id": {"$in": identificadores}}},
        {
            "$group": {
                "_id": None,
                "cantidad": {"$sum": "$items.cantidad"},
            }
        },
    ]
    resultado = list(database.reservas_stock.aggregate(pipeline))
    return resultado[0]["cantidad"] if resultado else 0


def crear_reserva_stock(orden_id, items):
    database = get_mongo_database()
    cantidades_por_producto = {}

    for item in items:
        producto_id = item["producto_id"]
        cantidades_por_producto[producto_id] = (
            cantidades_por_producto.get(producto_id, 0) + item["cantidad"]
        )

    creada_en = datetime.now(timezone.utc)
    expira_en = creada_en + timedelta(minutes=15)
    reserva = {
        "orden_id": orden_id,
        "items": items,
        "estado": "ACTIVA",
        "creada_en": creada_en,
        "expira_en": expira_en,
    }

    database.reservas_stock.create_index("orden_id", unique=True)
    token_bloqueo = str(uuid4())
    productos_bloqueados = []
    try:
        for producto_id in sorted(cantidades_por_producto, key=str):
            producto_id_mongo = _mongo_id(producto_id)
            ahora_bloqueo = datetime.now(timezone.utc)
            producto_bloqueado = database.productos.find_one_and_update(
                {
                    "_id": producto_id_mongo,
                    "activo": True,
                    "$or": [
                        {f"{CAMPO_BLOQUEO_RESERVA}.expira_en": {"$lte": ahora_bloqueo}},
                        {CAMPO_BLOQUEO_RESERVA: {"$exists": False}},
                    ],
                },
                {
                    "$set": {
                        f"{CAMPO_BLOQUEO_RESERVA}.token": token_bloqueo,
                        f"{CAMPO_BLOQUEO_RESERVA}.expira_en": (
                            ahora_bloqueo + DURACION_BLOQUEO
                        ),
                    }
                },
                return_document=ReturnDocument.AFTER,
                projection={"stock_fisico": 1},
            )
            if producto_bloqueado is None:
                raise ReservaConcurrenteError(
                    f"Producto no disponible o en proceso de reserva: {producto_id}"
                )
            productos_bloqueados.append(producto_id_mongo)

        ahora = datetime.now(timezone.utc)
        for producto_id, cantidad in cantidades_por_producto.items():
            producto = database.productos.find_one(
                {
                    "_id": _mongo_id(producto_id),
                    "activo": True,
                    f"{CAMPO_BLOQUEO_RESERVA}.token": token_bloqueo,
                },
                {"stock_fisico": 1},
            )
            if producto is None:
                raise StockInsuficienteError(
                    f"Producto no disponible o stock insuficiente: {producto_id}"
                )

            stock_reservado = _stock_reservado(database, producto_id, ahora)
            stock_disponible = producto["stock_fisico"] - stock_reservado
            if stock_disponible < cantidad:
                raise StockInsuficienteError(
                    f"Producto no disponible o stock insuficiente: {producto_id}"
                )

        resultado_reserva = database.reservas_stock.insert_one(reserva)
    except DuplicateKeyError as error:
        raise ReservaDuplicadaError(
            f"Ya existe una reserva para la orden {orden_id}"
        ) from error
    finally:
        for producto_id in productos_bloqueados:
            database.productos.update_one(
                {
                    "_id": producto_id,
                    f"{CAMPO_BLOQUEO_RESERVA}.token": token_bloqueo,
                },
                {"$unset": {CAMPO_BLOQUEO_RESERVA: ""}},
            )

    return {
        "reserva_id": str(resultado_reserva.inserted_id),
        "creada_en": creada_en,
        "expira_en": expira_en,
    }


def liberar_reserva_stock(orden_id):
    database = get_mongo_database()
    resultado = database.reservas_stock.update_one(
        {"orden_id": orden_id, "estado": "ACTIVA"},
        {"$set": {"estado": "LIBERADA"}},
    )
    return resultado.modified_count == 1


def liberar_reservas_vencidas():
    database = get_mongo_database()
    ahora = datetime.now(timezone.utc)
    resultado = database.reservas_stock.update_many(
        {"estado": "ACTIVA", "expira_en": {"$lte": ahora}},
        {"$set": {"estado": "LIBERADA"}},
    )
    return resultado.modified_count
