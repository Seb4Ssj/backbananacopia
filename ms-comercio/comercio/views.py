from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .serializers import CerrarOrdenSerializer, CheckoutSerializer, OrdenSerializer
from .services import CheckoutError, cerrar_orden, iniciar_checkout


@api_view(['POST'])
def iniciar_checkout_view(request):
    checkout_serializer = CheckoutSerializer(data=request.data)

    if not checkout_serializer.is_valid():
        return Response(
            checkout_serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )

    datos = checkout_serializer.validated_data

    try:
        orden = iniciar_checkout(
            usuario_id=datos['usuario_id'],
            items=datos['items'],
        )
    except CheckoutError as error:
        return Response(
            {'error': str(error)},
            status=status.HTTP_409_CONFLICT,
        )

    orden_serializer = OrdenSerializer(orden)

    return Response(
        orden_serializer.data,
        status=status.HTTP_201_CREATED,
    )


@api_view(['POST'])
def cerrar_orden_view(request, orden_id):
    cierre_serializer = CerrarOrdenSerializer(data=request.data)

    if not cierre_serializer.is_valid():
        return Response(
            cierre_serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        orden = cerrar_orden(
            orden_id=orden_id,
            nuevo_estado=cierre_serializer.validated_data['estado'],
        )
    except CheckoutError as error:
        return Response(
            {'error': str(error)},
            status=status.HTTP_409_CONFLICT,
        )

    return Response(
        OrdenSerializer(orden).data,
        status=status.HTTP_200_OK,
    )