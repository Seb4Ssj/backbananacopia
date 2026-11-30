import logging
from datetime import datetime, timezone

from pymongo.errors import PyMongoError
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import status

from config.mongo import get_mongo_database
from productos.consolidacion import EsServicioInterno
from reservas.serializers import CrearReservaSerializer
from reservas.services import (
    ReservaDuplicadaError,
    ReservaConcurrenteError,
    StockInsuficienteError,
    crear_reserva_stock,
    consolidar_reserva_stock,
    liberar_reserva_stock,
)

logger = logging.getLogger(__name__)


@api_view(["GET"])
@permission_classes([AllowAny])
def reservas_estado(request):
    try:
        database = get_mongo_database()
        database.command("ping")
        ahora = datetime.now(timezone.utc)
        reservas_activas = database.reservas_stock.count_documents(
            {"estado": "ACTIVA", "expira_en": {"$gt": ahora}}
        )
    except PyMongoError:
        logger.exception("No se pudo consultar el estado de MongoDB.")
        return Response(
            {"estado": "no disponible", "error": "MongoDB no está disponible."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    return Response(
        {
            "estado": "disponible",
            "reservas_activas": reservas_activas,
        },
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
@authentication_classes([])
@permission_classes([EsServicioInterno])
def crear_reserva(request):
    serializer = CrearReservaSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    try:
        resultado = crear_reserva_stock(**serializer.validated_data)
    except ReservaConcurrenteError as error:
        return Response(
            {"error": str(error)},
            status=status.HTTP_409_CONFLICT,
        )
    except StockInsuficienteError as error:
        return Response(
            {"error": str(error)},
            status=status.HTTP_409_CONFLICT,
        )
    except ReservaDuplicadaError as error:
        return Response(
            {"error": str(error)},
            status=status.HTTP_409_CONFLICT,
        )
    except PyMongoError:
        logger.exception("No se pudo crear la reserva en MongoDB.")
        return Response(
            {"error": "No se pudo completar la reserva por un error de MongoDB."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    return Response(
        {
            "reserva_id": resultado["reserva_id"],
            "estado": "ACTIVA",
            "creada_en": resultado["creada_en"],
            "expira_en": resultado["expira_en"],
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
@authentication_classes([])
@permission_classes([EsServicioInterno])
def liberar_reserva(request):
    data = request.data
    orden_id = data.get("orden_id") if isinstance(data, dict) else None
    if not isinstance(orden_id, str) or not orden_id.strip():
        return Response(
            {"error": "orden_id es obligatorio y debe ser texto no vacío."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        liberada = liberar_reserva_stock(orden_id.strip())
    except PyMongoError:
        logger.exception("No se pudo liberar la reserva en MongoDB.")
        return Response(
            {"error": "No se pudo completar la liberación por un error de MongoDB."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    if not liberada:
        return Response(
            {"error": "No existe una reserva activa para esa orden."},
            status=status.HTTP_404_NOT_FOUND,
        )

    return Response(
        {"orden_id": orden_id.strip(), "estado": "LIBERADA"},
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
@authentication_classes([])
@permission_classes([EsServicioInterno])
def consolidar_reserva(request):
    data = request.data
    orden_id = data.get("orden_id") if isinstance(data, dict) else None
    if not isinstance(orden_id, str) or not orden_id.strip():
        return Response(
            {"error": "orden_id es obligatorio y debe ser texto no vacío."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        consolidada = consolidar_reserva_stock(orden_id.strip())
    except StockInsuficienteError as error:
        return Response(
            {"error": str(error)},
            status=status.HTTP_409_CONFLICT,
        )
    except PyMongoError:
        logger.exception("No se pudo consolidar la reserva en MongoDB.")
        return Response(
            {"error": "No se pudo completar la consolidación por un error de MongoDB."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    if not consolidada:
        return Response(
            {"error": "No existe una reserva activa para esa orden."},
            status=status.HTTP_404_NOT_FOUND,
        )

    return Response(
        {"orden_id": orden_id.strip(), "estado": "CONSOLIDADA"},
        status=status.HTTP_200_OK,
    )
