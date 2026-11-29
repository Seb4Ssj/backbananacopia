from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .serializers import CheckoutSerializer, OrdenSerializer
from .services import CheckoutError, iniciar_checkout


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