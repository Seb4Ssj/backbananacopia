from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from contenidos.models import ConfiguracionTema, ContenidoSeccion, DEFAULTS_CONTENIDO
from contenidos.serializers import SERIALIZERS_SECCION, TemaSerializer
from usuarios.permissions import EsAdmin


@extend_schema(responses={200: TemaSerializer})
@api_view(['GET'])
@permission_classes([AllowAny])
def tema_activo(request):
    config = ConfiguracionTema.obtener_actual()
    return Response({'tema': config.tema}, status=status.HTTP_200_OK)


@extend_schema(request=TemaSerializer, responses={200: TemaSerializer})
@api_view(['PATCH'])
@permission_classes([EsAdmin])
def admin_tema(request):
    serializer = TemaSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    config = ConfiguracionTema.obtener_actual()
    config.tema = serializer.validated_data['tema']
    config.save(update_fields=['tema', 'updated'])
    return Response({'mensaje': 'Tema actualizado', 'tema': config.tema}, status=status.HTTP_200_OK)


@extend_schema(responses={200: OpenApiTypes.OBJECT})
@api_view(['GET'])
@permission_classes([AllowAny])
def contenidos_listar(request):
    return Response(ContenidoSeccion.obtener_todo(), status=status.HTTP_200_OK)


@extend_schema(
    methods=['GET'],
    responses={200: OpenApiTypes.OBJECT},
)
@extend_schema(
    methods=['PUT', 'PATCH'],
    request=OpenApiTypes.OBJECT,
    responses={200: OpenApiTypes.OBJECT},
)
@api_view(['GET', 'PUT', 'PATCH'])
@permission_classes([AllowAny])
def contenido_seccion(request, seccion):
    if seccion not in SERIALIZERS_SECCION:
        return Response({'error': 'Sección inexistente.'}, status=status.HTTP_404_NOT_FOUND)

    if request.method == 'GET':
        todo = ContenidoSeccion.obtener_todo()
        return Response(todo[seccion], status=status.HTTP_200_OK)

    if not EsAdmin().has_permission(request, None):
        if not request.user or not request.user.is_authenticated:
            return Response(
                {'error': 'Las credenciales de autenticación no se proveyeron.'},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        return Response(
            {'error': EsAdmin.message},
            status=status.HTTP_403_FORBIDDEN,
        )

    serializer_cls = SERIALIZERS_SECCION[seccion]
    if request.method == 'PATCH':
        actual = ContenidoSeccion.obtener_todo()[seccion]
        datos_entrada = {**actual, **request.data}
    else:
        datos_entrada = request.data

    serializer = serializer_cls(data=datos_entrada)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    obj, _ = ContenidoSeccion.objects.get_or_create(
        seccion=seccion,
        defaults={'datos': DEFAULTS_CONTENIDO[seccion]},
    )
    obj.datos = serializer.validated_data
    obj.save(update_fields=['datos', 'updated'])

    return Response(
        {'mensaje': 'Contenido actualizado', 'seccion': seccion, 'data': obj.datos},
        status=status.HTTP_200_OK,
    )
