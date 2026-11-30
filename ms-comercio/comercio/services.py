import json
from decimal import Decimal, InvalidOperation
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings
from django.db import transaction

from .models import DetalleOrden, Orden


class CheckoutError(Exception):
    pass


def iniciar_checkout(usuario_id, items):
    if not items:
        raise CheckoutError("La orden debe incluir al menos un producto.")

    calculados = []

    try:
        for item in items:
            precio_unitario = Decimal(str(item["precio_unitario"]))
            cantidad = int(item["cantidad"])

            if precio_unitario < 0:
                raise CheckoutError("El precio unitario no puede ser negativo.")

            if cantidad < 1:
                raise CheckoutError("La cantidad debe ser al menos 1.")

            subtotal = precio_unitario * cantidad
            calculados.append(
                {
                    "producto_id": str(item["producto_id"]),
                    "nombre_producto": str(item["nombre_producto"]),
                    "precio_unitario": precio_unitario,
                    "cantidad": cantidad,
                    "subtotal": subtotal,
                }
            )
    except (KeyError, InvalidOperation, ValueError, TypeError) as error:
        raise CheckoutError("Los datos de los productos no son válidos.") from error

    total = sum(
        (item["subtotal"] for item in calculados),
        start=Decimal("0"),
    )

    with transaction.atomic():
        orden = Orden.objects.create(
            usuario_id=usuario_id,
            estado=Orden.Estado.PENDIENTE,
            total=total,
        )

        DetalleOrden.objects.bulk_create(
            [
                DetalleOrden(
                    orden=orden,
                    producto_id=item["producto_id"],
                    nombre_producto=item["nombre_producto"],
                    precio_unitario=item["precio_unitario"],
                    cantidad=item["cantidad"],
                    subtotal=item["subtotal"],
                )
                for item in calculados
            ]
        )

    reserva_url = (
        f"{getattr(settings, 'CATALOGO_URL', 'http://localhost:8000').rstrip('/')}"
        "/api/reservas/"
    )
    reserva_payload = {
        "orden_id": str(orden.id),
        "items": [
            {
                "producto_id": item["producto_id"],
                "cantidad": item["cantidad"],
            }
            for item in calculados
        ],
    }

    request = Request(
        reserva_url,
        data=json.dumps(reserva_payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "X-Service-Token": getattr(settings, "SERVICE_TOKEN", ""),
        },
        method="POST",
    )

    try:
        with urlopen(request, timeout=10) as response:
            if response.status != 201:
                raise CheckoutError(
                    "La reserva no pudo completarse correctamente."
                )
    except HTTPError as error:
        try:
            response_body = json.loads(error.read().decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            response_body = {}

        detalle = response_body.get("error")
        if not detalle:
            detalle = "No hay stock disponible para completar la compra."

        orden.estado = Orden.Estado.CANCELADA
        orden.save(update_fields=["estado"])
        raise CheckoutError(f"No se pudo reservar el pedido: {detalle}") from error
    except (URLError, TimeoutError) as error:
        orden.estado = Orden.Estado.CANCELADA
        orden.save(update_fields=["estado"])
        raise CheckoutError(
            "No se pudo conectar con el servicio de catálogo."
        ) from error
    except CheckoutError as error:
        orden.estado = Orden.Estado.CANCELADA
        orden.save(update_fields=["estado"])
        raise error

    return orden


def _cerrar_reserva_catalogo(orden_id, nuevo_estado):
    accion = {
        Orden.Estado.PAGADA: "consolidar",
        Orden.Estado.CANCELADA: "liberar",
    }[nuevo_estado]
    reserva_url = (
        f"{getattr(settings, 'CATALOGO_URL', 'http://localhost:8000').rstrip('/')}"
        f"/api/reservas/{accion}/"
    )
    request = Request(
        reserva_url,
        data=json.dumps({"orden_id": str(orden_id)}).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "X-Service-Token": getattr(settings, "SERVICE_TOKEN", ""),
        },
        method="POST",
    )

    try:
        with urlopen(request, timeout=10) as response:
            if response.status != 200:
                raise CheckoutError(
                    f"No se pudo {accion} la reserva de la orden."
                )
    except HTTPError as error:
        try:
            response_body = json.loads(error.read().decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            response_body = {}

        detalle = response_body.get("error")
        if not detalle:
            detalle = f"No se pudo {accion} la reserva de la orden."
        raise CheckoutError(detalle) from error
    except (URLError, TimeoutError) as error:
        raise CheckoutError(
            "No se pudo conectar con el servicio de catálogo."
        ) from error


def cerrar_orden(orden_id, nuevo_estado):
    estados_cierre = {Orden.Estado.PAGADA, Orden.Estado.CANCELADA}
    if nuevo_estado not in estados_cierre:
        raise CheckoutError("El estado de cierre debe ser PAGADA o CANCELADA.")

    try:
        with transaction.atomic():
            orden = Orden.objects.select_for_update().get(pk=orden_id)
            if orden.estado != Orden.Estado.PENDIENTE:
                raise CheckoutError(
                    "Solo se pueden cerrar órdenes que estén PENDIENTES."
                )

            _cerrar_reserva_catalogo(orden.id, nuevo_estado)
            orden.estado = nuevo_estado
            orden.save(update_fields=["estado"])
    except Orden.DoesNotExist as error:
        raise CheckoutError("No existe la orden indicada.") from error

    return orden