from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from productos.permissions import EsAdmin
from productos.serializers import (
    AjustarStockSerializer,
    MovimientoStockSerializer,
    ProductoAdminSerializer,
    ProductoCrearSerializer,
    ProductoEditarSerializer,
    ProductoEstadoSerializer,
    ProductoPublicoPaginadoSerializer,
    ProductoPublicoSerializer,
)
from productos.services import (
    ajustar_stock,
    cambiar_estado,
    crear_producto,
    editar_producto,
    listar_admin,
    listar_movimientos,
    listar_publico,
    obtener_publico,
)

NO_ENCONTRADO = {'error': 'Producto no encontrado.'}


# ==============================================================================
# ENDPOINTS PÚBLICOS (RF-20, RF-21, CC-06)
# ==============================================================================

@extend_schema(
    operation_id="productos_publicos_lista",
    summary="Listado público paginado de productos",
    description="Retorna el catálogo público de productos activos con stock disponible calculado (CC-06, RNF-03).",
    parameters=[
        OpenApiParameter('page', OpenApiTypes.INT, description='Número de página (default 1)', required=False),
        OpenApiParameter('pageSize', OpenApiTypes.INT, description='Cantidad por página (máx 50, default 8)', required=False),
        OpenApiParameter('categoria', OpenApiTypes.STR, description='Filtrar por categoría', required=False),
        OpenApiParameter('search', OpenApiTypes.STR, description='Buscar por nombre', required=False),
    ],
    responses={200: ProductoPublicoPaginadoSerializer},
)
@api_view(['GET'])
@permission_classes([AllowAny])
def productos_publicos_lista(request):
    page = request.query_params.get('page', 1)
    page_size = request.query_params.get('pageSize', 8)
    categoria = request.query_params.get('categoria', None)
    search = request.query_params.get('search', None)

    resultado = listar_publico(page=page, page_size=page_size, categoria=categoria, search=search)
    serializer = ProductoPublicoPaginadoSerializer(resultado)
    return Response(serializer.data, status=status.HTTP_200_OK)


@extend_schema(
    operation_id="productos_publicos_detalle",
    summary="Detalle público de un producto",
    description="Retorna la ficha del producto activo identificado por su SKU o ID (RF-21).",
    responses={200: ProductoPublicoSerializer, 404: OpenApiTypes.OBJECT},
)
@api_view(['GET'])
@permission_classes([AllowAny])
def productos_publicos_detalle(request, id):
    producto = obtener_publico(id)
    if not producto:
        return Response(NO_ENCONTRADO, status=status.HTTP_404_NOT_FOUND)
    serializer = ProductoPublicoSerializer(producto)
    return Response(serializer.data, status=status.HTTP_200_OK)


# ==============================================================================
# ENDPOINTS DE ADMINISTRACIÓN (RF-16, RF-17, RF-18, RF-19)
# ==============================================================================

@extend_schema(
    methods=['GET'],
    summary="Listado de productos (Admin)",
    description="Retorna todos los productos incluyendo stock físico, reservado y estado.",
    responses={200: ProductoAdminSerializer(many=True)},
)
@extend_schema(
    methods=['POST'],
    summary="Crear producto (Admin)",
    description="Crea un nuevo producto en MongoDB Atlas con inventario inicial.",
    request=ProductoCrearSerializer,
    responses={201: ProductoAdminSerializer, 400: OpenApiTypes.OBJECT},
)
@api_view(['GET', 'POST'])
@permission_classes([EsAdmin])
def admin_productos_lista(request):
    if request.method == 'GET':
        items = listar_admin()
        serializer = ProductoAdminSerializer(items, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    serializer = ProductoCrearSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    nuevo = crear_producto(serializer.validated_data)
    return Response(ProductoAdminSerializer(nuevo).data, status=status.HTTP_201_CREATED)


@extend_schema(
    methods=['PUT'],
    summary="Editar producto (Admin)",
    description="Actualiza nombre, descripción, precio e imágenes de un producto existente. El ID es inmutable (RF-17).",
    request=ProductoEditarSerializer,
    responses={200: ProductoAdminSerializer, 400: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT},
)
@api_view(['PUT'])
@permission_classes([EsAdmin])
def admin_productos_detalle(request, id):
    serializer = ProductoEditarSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    actualizado = editar_producto(id, serializer.validated_data)
    if not actualizado:
        return Response(NO_ENCONTRADO, status=status.HTTP_404_NOT_FOUND)

    return Response(ProductoAdminSerializer(actualizado).data, status=status.HTTP_200_OK)


@extend_schema(
    methods=['PATCH'],
    summary="Cambiar estado del producto (Admin)",
    description="Activa o desactiva un producto en el catálogo sin eliminarlo ni tocar reservas (RF-18).",
    request=ProductoEstadoSerializer,
    responses={200: ProductoAdminSerializer, 400: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT},
)
@api_view(['PATCH'])
@permission_classes([EsAdmin])
def admin_productos_estado(request, id):
    serializer = ProductoEstadoSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    activo = serializer.validated_data['activo']
    actualizado = cambiar_estado(id, activo)
    if not actualizado:
        return Response(NO_ENCONTRADO, status=status.HTTP_404_NOT_FOUND)

    return Response(ProductoAdminSerializer(actualizado).data, status=status.HTTP_200_OK)


@extend_schema(
    methods=['POST'],
    summary="Ajustar stock físico (Admin)",
    description="Modifica el stock físico y guarda registro en el historial de movimientos (RF-19). Nunca puede ser inferior al reservado.",
    request=AjustarStockSerializer,
    responses={200: ProductoAdminSerializer, 400: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
)
@api_view(['POST'])
@permission_classes([EsAdmin])
def admin_productos_stock(request, id):
    serializer = AjustarStockSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    data = serializer.validated_data
    nuevo_valor = data.get('stock_fisico')
    if nuevo_valor is None:
        nuevo_valor = data.get('nuevoValor')

    admin_user = getattr(request, 'admin_user', {})
    admin_email = admin_user.get('email') or admin_user.get('correo') or 'admin@bananascript.cl'

    actualizado, error_msg = ajustar_stock(id, nuevo_valor, admin_email=admin_email)
    if error_msg:
        if 'menor al stock reservado' in error_msg:
            return Response({'stock_fisico': error_msg}, status=status.HTTP_409_CONFLICT)
        return Response({'error': error_msg}, status=status.HTTP_404_NOT_FOUND)

    return Response(ProductoAdminSerializer(actualizado).data, status=status.HTTP_200_OK)


@extend_schema(
    methods=['GET'],
    summary="Historial de movimientos de stock (Admin)",
    description="Retorna la lista de auditoría con los cambios de stock físico realizados por administradores.",
    responses={200: MovimientoStockSerializer(many=True)},
)
@api_view(['GET'])
@permission_classes([EsAdmin])
def admin_productos_movimientos(request):
    movimientos = listar_movimientos()
    serializer = MovimientoStockSerializer(movimientos, many=True)
    return Response(serializer.data, status=status.HTTP_200_OK)
