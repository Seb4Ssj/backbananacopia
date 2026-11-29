from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from usuarios.models import MensajeContacto, Usuario

ROLES_VALIDOS = [Usuario.ROL_ADMIN, Usuario.ROL_CLIENTE]


def _validar_email_unico(value, instance=None):
    value = value.strip().lower()
    qs = Usuario.objects.filter(email__iexact=value)
    if instance:
        qs = qs.exclude(pk=instance.pk)
    if qs.exists():
        raise serializers.ValidationError('Ya existe un usuario con este email.')
    return value


class UsuarioSerializer(serializers.ModelSerializer):
    """Lectura de usuarios."""
    class Meta:
        model = Usuario
        fields = ['id', 'nombre', 'apellido', 'email', 'rol', 'state', 'created', 'updated']
        read_only_fields = fields


class UsuarioCrearSerializer(serializers.ModelSerializer):
    """Creación individual por un admin (RF-11). El usuario queda 'Pendiente' hasta activarse."""
    rol = serializers.ChoiceField(choices=ROLES_VALIDOS, default=Usuario.ROL_CLIENTE)

    class Meta:
        model = Usuario
        fields = ['id', 'nombre', 'apellido', 'email', 'rol']
        read_only_fields = ['id']

    def validate_email(self, value):
        return _validar_email_unico(value)


class RegistroClienteSerializer(serializers.ModelSerializer):
    """Auto-registro público: siempre crea con rol CLIENTE y estado Pendiente."""
    class Meta:
        model = Usuario
        fields = ['id', 'nombre', 'apellido', 'email']
        read_only_fields = ['id']

    def validate_email(self, value):
        return _validar_email_unico(value)


class UsuarioEditarSerializer(serializers.ModelSerializer):
    """Edición de otros usuarios por un admin (RF-13). El estado se cambia solo vía bloquear/desbloquear."""
    rol = serializers.ChoiceField(choices=ROLES_VALIDOS, required=False)

    class Meta:
        model = Usuario
        fields = ['nombre', 'apellido', 'email', 'rol']

    def validate_email(self, value):
        return _validar_email_unico(value, instance=self.instance)

    def validate_rol(self, value):
        # RF-15: no se puede quitar el rol al último administrador activo
        if self.instance and value != Usuario.ROL_ADMIN and self.instance.es_ultimo_admin():
            raise serializers.ValidationError(
                'No se puede quitar el rol de administrador al último administrador activo.'
            )
        return value


class ActivacionSerializer(serializers.Serializer):
    token = serializers.CharField()
    password = serializers.CharField(write_only=True, min_length=8)
    password_confirm = serializers.CharField(write_only=True)

    def validate(self, attrs):
        if attrs['password'] != attrs['password_confirm']:
            raise serializers.ValidationError({'password_confirm': 'Las contraseñas no coinciden.'})
        validate_password(attrs['password'])
        return attrs



class MensajeContactoCrearSerializer(serializers.ModelSerializer):
    """
    Entrada pública del formulario de contacto (RF-05).
    Acepta 'contenido' como alias de 'mensaje' para facilitar la conexión con el frontend.
    """
    nombre = serializers.CharField(min_length=2, max_length=100)
    correo = serializers.EmailField()
    asunto = serializers.CharField(max_length=150, required=False, allow_blank=True, default='')
    mensaje = serializers.CharField(min_length=10, max_length=2000, required=False)
    contenido = serializers.CharField(min_length=10, max_length=2000, required=False, write_only=True)

    class Meta:
        model = MensajeContacto
        fields = ['nombre', 'correo', 'asunto', 'mensaje', 'contenido']

    def validate(self, attrs):
        contenido = attrs.pop('contenido', None)
        if not attrs.get('mensaje') and contenido:
            attrs['mensaje'] = contenido
        if not attrs.get('mensaje'):
            raise serializers.ValidationError({'mensaje': 'Este campo es requerido.'})
        return attrs


class MensajeContactoSerializer(serializers.ModelSerializer):
    """Lectura de mensajes para el administrador (RF-06)."""
    class Meta:
        model = MensajeContacto
        fields = ['id', 'nombre', 'correo', 'asunto', 'mensaje', 'leido', 'fecha_creacion']
        read_only_fields = fields
