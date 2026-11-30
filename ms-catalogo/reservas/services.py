from datetime import datetime, timedelta, timezone
from uuid import uuid4

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError, PyMongoError

from config.mongo import get_mongo_database


class StockInsuficienteError(Exception):
    pass


class ReservaConcurrenteError(StockInsuficienteError):
    pass


class ReservaDuplicadaError(Exception):
    pass


CAMPO_BLOQUEO_RESERVA = "bloqueo_reserva"
DURACION_BLOQUEO = timedelta(minutes=5)


def filtro_producto(producto_id):
    identificadores = [
        {"sku": producto_id},
        {"_id": producto_id},
    ]
    if ObjectId.is_valid(producto_id):
        identificadores.append({"_id": ObjectId(producto_id)})
    return {"$or": identificadores}


def _cantidades_por_producto(items):
    cantidades = {}
    for item in items:
        producto_id = item["producto_id"]
        cantidades[producto_id] = cantidades.get(producto_id, 0) + item["cantidad"]
    return cantidades


def _ajustar_stock_reservado(database, cantidades, factor):
    for producto_id, cantidad in cantidades.items():
        filtro = filtro_producto(producto_id)
        if factor < 0:
            filtro["$expr"] = {
                "$gte": [
                    {"$ifNull": ["$stock.reservado", 0]},
                    cantidad,
                ]
            }
        resultado = database.productos.update_one(
            filtro,
            {"$inc": {"stock.reservado": factor * cantidad}},
        )
        if resultado.modified_count != 1:
            raise RuntimeError(
                f"No se pudo actualizar stock.reservado del producto {producto_id}"
            )


def crear_reserva_stock(orden_id, items):
    database = get_mongo_database()
    cantidades_por_producto = _cantidades_por_producto(items)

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
    cantidades_aplicadas = {}
    try:
        for producto_id in sorted(cantidades_por_producto, key=str):
            ahora_bloqueo = datetime.now(timezone.utc)
            producto_bloqueado = database.productos.find_one_and_update(
                {
                    "$and": [
                        filtro_producto(producto_id),
                        {
                            "activo": True,
                            "$or": [
                                {
                                    f"{CAMPO_BLOQUEO_RESERVA}.expira_en": {
                                        "$lte": ahora_bloqueo
                                    }
                                },
                                {CAMPO_BLOQUEO_RESERVA: {"$exists": False}},
                            ],
                        },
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
                projection={"_id": 1, "stock.fisico": 1, "stock.reservado": 1},
            )
            if producto_bloqueado is None:
                raise ReservaConcurrenteError(
                    f"Producto no disponible o en proceso de reserva: {producto_id}"
                )
            productos_bloqueados.append(producto_bloqueado["_id"])

        for producto_id, cantidad in cantidades_por_producto.items():
            producto = database.productos.find_one(
                {
                    "$and": [
                        filtro_producto(producto_id),
                        {
                            "activo": True,
                            f"{CAMPO_BLOQUEO_RESERVA}.token": token_bloqueo,
                        },
                    ],
                },
                {"stock.fisico": 1, "stock.reservado": 1},
            )
            if producto is None:
                raise StockInsuficienteError(
                    f"Producto no disponible o stock insuficiente: {producto_id}"
                )

            stock = producto.get("stock", {})
            stock_fisico = stock.get("fisico")
            stock_reservado = stock.get("reservado", 0)
            if stock_fisico is None or stock_reservado is None:
                raise StockInsuficienteError(
                    f"Stock no configurado correctamente para el producto {producto_id}"
                )
            stock_disponible = stock_fisico - stock_reservado
            if stock_disponible < cantidad:
                raise StockInsuficienteError(
                    f"Producto no disponible o stock insuficiente: {producto_id}"
                )

        for producto_id, cantidad in cantidades_por_producto.items():
            resultado = database.productos.update_one(
                {
                    "$and": [
                        filtro_producto(producto_id),
                        {
                            "activo": True,
                            f"{CAMPO_BLOQUEO_RESERVA}.token": token_bloqueo,
                            "$expr": {
                                "$gte": [
                                    {
                                        "$subtract": [
                                            "$stock.fisico",
                                            {"$ifNull": ["$stock.reservado", 0]},
                                        ]
                                    },
                                    cantidad,
                                ]
                            },
                        },
                    ]
                },
                {"$inc": {"stock.reservado": cantidad}},
            )
            if resultado.modified_count != 1:
                raise StockInsuficienteError(
                    f"Stock insuficiente para el producto {producto_id}"
                )
            cantidades_aplicadas[producto_id] = cantidad

        resultado_reserva = database.reservas_stock.insert_one(reserva)
    except DuplicateKeyError as error:
        _ajustar_stock_reservado(database, cantidades_aplicadas, -1)
        raise ReservaDuplicadaError(
            f"Ya existe una reserva para la orden {orden_id}"
        ) from error
    except StockInsuficienteError:
        _ajustar_stock_reservado(database, cantidades_aplicadas, -1)
        raise
    except PyMongoError:
        _ajustar_stock_reservado(database, cantidades_aplicadas, -1)
        raise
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
    reserva = database.reservas_stock.find_one_and_update(
        {"orden_id": orden_id, "estado": "ACTIVA"},
        {"$set": {"estado": "LIBERADA"}},
        return_document=ReturnDocument.BEFORE,
    )
    if reserva is None:
        return False

    _ajustar_stock_reservado(
        database,
        _cantidades_por_producto(reserva["items"]),
        -1,
    )
    return True


def consolidar_reserva_stock(orden_id):
    database = get_mongo_database()
    reserva = database.reservas_stock.find_one_and_update(
        {"orden_id": orden_id, "estado": "ACTIVA"},
        {"$set": {"estado": "CONSOLIDANDO"}},
        return_document=ReturnDocument.BEFORE,
    )
    if reserva is None:
        return False

    cantidades_por_producto = _cantidades_por_producto(reserva["items"])
    token_bloqueo = str(uuid4())
    productos_bloqueados = []
    cantidades_aplicadas = {}

    try:
        for producto_id in sorted(cantidades_por_producto, key=str):
            ahora_bloqueo = datetime.now(timezone.utc)
            producto_bloqueado = database.productos.find_one_and_update(
                {
                    "$and": [
                        filtro_producto(producto_id),
                        {
                            "$or": [
                                {
                                    f"{CAMPO_BLOQUEO_RESERVA}.expira_en": {
                                        "$lte": ahora_bloqueo
                                    }
                                },
                                {CAMPO_BLOQUEO_RESERVA: {"$exists": False}},
                            ],
                        },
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
                projection={"_id": 1},
            )
            if producto_bloqueado is None:
                raise ReservaConcurrenteError(
                    f"Producto en proceso de actualización: {producto_id}"
                )
            productos_bloqueados.append(producto_bloqueado["_id"])

        for producto_id, cantidad in cantidades_por_producto.items():
            resultado = database.productos.update_one(
                {
                    "$and": [
                        filtro_producto(producto_id),
                        {
                            f"{CAMPO_BLOQUEO_RESERVA}.token": token_bloqueo,
                            "$expr": {
                                "$and": [
                                    {
                                        "$gte": [
                                            {"$ifNull": ["$stock.fisico", 0]},
                                            cantidad,
                                        ]
                                    },
                                    {
                                        "$gte": [
                                            {"$ifNull": ["$stock.reservado", 0]},
                                            cantidad,
                                        ]
                                    },
                                ]
                            },
                        },
                    ]
                },
                {
                    "$inc": {
                        "stock.fisico": -cantidad,
                        "stock.reservado": -cantidad,
                    }
                },
            )
            if resultado.modified_count != 1:
                raise StockInsuficienteError(
                    f"No se pudo consolidar el stock del producto {producto_id}"
                )
            cantidades_aplicadas[producto_id] = cantidad

        resultado_reserva = database.reservas_stock.update_one(
            {"_id": reserva["_id"], "estado": "CONSOLIDANDO"},
            {"$set": {"estado": "CONSOLIDADA"}},
        )
        if resultado_reserva.modified_count != 1:
            raise RuntimeError(
                f"No se pudo finalizar la consolidación de la orden {orden_id}"
            )
    except (StockInsuficienteError, PyMongoError, RuntimeError):
        for producto_id, cantidad in cantidades_aplicadas.items():
            resultado = database.productos.update_one(
                {
                    "$and": [
                        filtro_producto(producto_id),
                        {f"{CAMPO_BLOQUEO_RESERVA}.token": token_bloqueo},
                    ],
                },
                {
                    "$inc": {
                        "stock.fisico": cantidad,
                        "stock.reservado": cantidad,
                    }
                },
            )
            if resultado.modified_count != 1:
                raise RuntimeError(
                    f"No se pudo revertir el stock del producto {producto_id}"
                )

        resultado_reserva = database.reservas_stock.update_one(
            {"_id": reserva["_id"], "estado": "CONSOLIDANDO"},
            {"$set": {"estado": "ACTIVA"}},
        )
        if resultado_reserva.modified_count != 1:
            raise RuntimeError(
                f"No se pudo restaurar la reserva de la orden {orden_id}"
            )
        raise
    finally:
        for producto_id in productos_bloqueados:
            database.productos.update_one(
                {
                    "_id": producto_id,
                    f"{CAMPO_BLOQUEO_RESERVA}.token": token_bloqueo,
                },
                {"$unset": {CAMPO_BLOQUEO_RESERVA: ""}},
            )

    return True


def liberar_reservas_vencidas():
    database = get_mongo_database()
    ahora = datetime.now(timezone.utc)
    vencidas = database.reservas_stock.find(
        {"estado": "ACTIVA", "expira_en": {"$lte": ahora}},
        {"_id": 1, "orden_id": 1},
    )
    liberadas = 0
    for reserva in vencidas:
        liberadas += liberar_reserva_stock(reserva["orden_id"])
    return liberadas
