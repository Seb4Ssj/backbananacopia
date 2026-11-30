from rest_framework import serializers


class ReservaItemSerializer(serializers.Serializer):
    producto_id = serializers.CharField()
    cantidad = serializers.IntegerField(min_value=1)


class CrearReservaSerializer(serializers.Serializer):
    orden_id = serializers.CharField()
    items = ReservaItemSerializer(many=True, allow_empty=False)
