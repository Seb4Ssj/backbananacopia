import re
from rest_framework import serializers

from contenidos.models import ConfiguracionTema


class TemaSerializer(serializers.Serializer):
    tema = serializers.ChoiceField(choices=[c[0] for c in ConfiguracionTema.TEMAS])


class InicioSerializer(serializers.Serializer):
    heroTitulo = serializers.CharField(min_length=1, max_length=80, trim_whitespace=True)
    heroTexto = serializers.CharField(min_length=1, max_length=300, trim_whitespace=True)
    bannerImagen = serializers.URLField(max_length=500)
    logo_url = serializers.URLField(max_length=500, required=False, allow_blank=True, default='')
    ctaTexto = serializers.CharField(min_length=1, max_length=30, trim_whitespace=True)
    ctaEnlace = serializers.CharField(min_length=1, max_length=300, trim_whitespace=True)
    promoTexto = serializers.CharField(max_length=120, required=False, allow_blank=True, default='', trim_whitespace=True)

    def validate_ctaEnlace(self, value):
        if value.startswith('/') or re.match(r'^https?://', value, re.IGNORECASE):
            return value
        raise serializers.ValidationError('Debe ser una ruta (/catalogo) o una URL http(s).')


class QuienesSerializer(serializers.Serializer):
    titulo = serializers.CharField(min_length=1, max_length=80, trim_whitespace=True)
    intro = serializers.CharField(min_length=1, max_length=400, trim_whitespace=True)
    mision = serializers.CharField(min_length=1, max_length=600, trim_whitespace=True)
    vision = serializers.CharField(min_length=1, max_length=600, trim_whitespace=True)


class ContactoSerializer(serializers.Serializer):
    intro = serializers.CharField(min_length=1, max_length=300, trim_whitespace=True)
    direccion = serializers.CharField(min_length=1, max_length=150, trim_whitespace=True)
    correo = serializers.EmailField()
    telefono = serializers.CharField(min_length=7, max_length=30, trim_whitespace=True)

    def validate_telefono(self, value):
        if not re.match(r'^\+?[0-9\s\-()]{7,20}$', value):
            raise serializers.ValidationError('Teléfono inválido (ej: +56 9 1234 5678).')
        return value


SERIALIZERS_SECCION = {
    'inicio': InicioSerializer,
    'quienes': QuienesSerializer,
    'contacto': ContactoSerializer,
}
