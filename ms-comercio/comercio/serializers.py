from rest_framework import serializers

from .models import DetalleOrden, Orden


class CheckoutItemSerializer(serializers.Serializer):
    producto_id = serializers.CharField()
    nombre_producto = serializers.CharField()
    precio_unitario = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=0,
    )
    cantidad = serializers.IntegerField(min_value=1)


class CheckoutSerializer(serializers.Serializer):
    usuario_id = serializers.IntegerField(min_value=1)
    items = CheckoutItemSerializer(many=True, allow_empty=False)


class CerrarOrdenSerializer(serializers.Serializer):
    estado = serializers.ChoiceField(
        choices=[Orden.Estado.PAGADA, Orden.Estado.CANCELADA],
    )


class DetalleOrdenSerializer(serializers.ModelSerializer):
    class Meta:
        model = DetalleOrden
        fields = [
            'id',
            'producto_id',
            'nombre_producto',
            'precio_unitario',
            'cantidad',
            'subtotal',
        ]


class OrdenSerializer(serializers.ModelSerializer):
    detalles = DetalleOrdenSerializer(many=True, read_only=True)

    class Meta:
        model = Orden
        fields = [
            'id',
            'usuario_id',
            'estado',
            'total',
            'creada_en',
            'detalles',
        ]