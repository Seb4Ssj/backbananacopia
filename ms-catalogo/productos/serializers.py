import re
from rest_framework import serializers

URL_REGEX = re.compile(r'^https?://[^\s/$.?#].[^\s]*$', re.IGNORECASE)

class StockSerializer(serializers.Serializer):
    fisico = serializers.IntegerField(default=0, min_value=0)
    reservado = serializers.IntegerField(default=0, min_value=0)


class ProductoPublicoSerializer(serializers.Serializer):
    """
    DTO público (Criterio CC-06): No expone stock físico ni reservado,
    solo disponibilidad calculada.
    """
    id = serializers.CharField(help_text="Identificador público (SKU o ID del documento)")
    sku = serializers.CharField(required=False, allow_blank=True)
    nombre = serializers.CharField()
    descripcion = serializers.CharField()
    categoria = serializers.CharField(required=False, allow_blank=True)
    precio = serializers.IntegerField()
    moneda = serializers.CharField(default="CLP")
    imagenes = serializers.ListField(child=serializers.CharField(), default=list)
    imagen = serializers.CharField(required=False, allow_blank=True)
    disponible = serializers.IntegerField(help_text="Stock disponible para compra (fisico - reservado)")


class ProductoPublicoPaginadoSerializer(serializers.Serializer):
    items = ProductoPublicoSerializer(many=True)
    total = serializers.IntegerField()
    page = serializers.IntegerField()
    pageSize = serializers.IntegerField()
    totalPages = serializers.IntegerField()


class ProductoAdminSerializer(serializers.Serializer):
    """
    DTO completo para la vista de administración (incluye stock físico y reservado).
    """
    id = serializers.CharField()
    _id = serializers.CharField(required=False)
    sku = serializers.CharField()
    nombre = serializers.CharField()
    descripcion = serializers.CharField()
    categoria = serializers.CharField(required=False, allow_blank=True)
    precio = serializers.IntegerField()
    moneda = serializers.CharField(default="CLP")
    stock = StockSerializer()
    stock_fisico = serializers.IntegerField()
    stock_reservado = serializers.IntegerField()
    disponible = serializers.IntegerField()
    imagenes = serializers.ListField(child=serializers.CharField(), default=list)
    activo = serializers.BooleanField()
    version = serializers.IntegerField(default=1)
    creado_en = serializers.DateTimeField()
    actualizado_en = serializers.DateTimeField()


class ProductoCrearSerializer(serializers.Serializer):
    sku = serializers.CharField(required=False, max_length=50, allow_blank=True)
    nombre = serializers.CharField(min_length=1, max_length=120)
    descripcion = serializers.CharField(min_length=1, max_length=2000)
    categoria = serializers.CharField(required=False, default="General", max_length=100)
    precio = serializers.IntegerField(min_value=1)
    moneda = serializers.CharField(required=False, default="CLP", max_length=10)
    stock_fisico = serializers.IntegerField(required=False, default=0, min_value=0)
    imagenes = serializers.ListField(child=serializers.CharField(), required=False, default=list)
    activo = serializers.BooleanField(required=False, default=True)

    def validate_precio(self, value):
        if value <= 0:
            raise serializers.ValidationError('El precio debe ser un entero positivo (CLP).')
        return value

    def validate_stock_fisico(self, value):
        if value < 0:
            raise serializers.ValidationError('El stock debe ser un entero mayor o igual a 0.')
        return value

    def validate_imagenes(self, value):
        urls = [str(x).strip() for x in value if str(x).strip()]
        if len(urls) > 6:
            raise serializers.ValidationError(f'Puedes ingresar como máximo 6 imágenes (ingresaste {len(urls)}).')
        for u in urls:
            if not URL_REGEX.match(u):
                raise serializers.ValidationError(f'"{u}" no es una URL http(s) válida.')
        return urls


class ProductoEditarSerializer(serializers.Serializer):
    nombre = serializers.CharField(min_length=1, max_length=120)
    descripcion = serializers.CharField(min_length=1, max_length=2000)
    categoria = serializers.CharField(required=False, max_length=100)
    precio = serializers.IntegerField(min_value=1)
    imagenes = serializers.ListField(child=serializers.CharField(), required=False)

    def validate_precio(self, value):
        if value <= 0:
            raise serializers.ValidationError('El precio debe ser un entero positivo (CLP).')
        return value

    def validate_imagenes(self, value):
        urls = [str(x).strip() for x in value if str(x).strip()]
        if len(urls) > 6:
            raise serializers.ValidationError(f'Puedes ingresar como máximo 6 imágenes (ingresaste {len(urls)}).')
        for u in urls:
            if not URL_REGEX.match(u):
                raise serializers.ValidationError(f'"{u}" no es una URL http(s) válida.')
        return urls


class ProductoEstadoSerializer(serializers.Serializer):
    activo = serializers.BooleanField()


class AjustarStockSerializer(serializers.Serializer):
    stock_fisico = serializers.IntegerField(required=False, min_value=0)
    nuevoValor = serializers.IntegerField(required=False, min_value=0)

    def validate(self, attrs):
        if 'stock_fisico' not in attrs and 'nuevoValor' not in attrs:
            raise serializers.ValidationError({'stock_fisico': 'Debes enviar stock_fisico o nuevoValor.'})
        return attrs


class MovimientoStockSerializer(serializers.Serializer):
    id = serializers.CharField(required=False)
    productoId = serializers.CharField()
    productoNombre = serializers.CharField()
    anterior = serializers.IntegerField()
    nuevo = serializers.IntegerField()
    admin = serializers.CharField()
    fecha = serializers.DateTimeField()
