import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone


class Usuario(models.Model):
    ROL_ADMIN = 'ADMIN'
    ROL_CLIENTE = 'CLIENTE'

    STATE_PENDIENTE = 'Pendiente'
    STATE_ACTIVO = 'Activo'
    STATE_BLOQUEADO = 'Bloqueado'

    nombre = models.CharField(max_length=100)
    apellido = models.CharField(max_length=100)
    email = models.EmailField(unique=True)
    rol = models.CharField(max_length=20, default=ROL_CLIENTE)
    state = models.CharField(max_length=100, null=True, blank=True, default=STATE_ACTIVO)

    # Cuenta de autenticación (django.contrib.auth) usada por el login JWT
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='perfil',
    )

    # Activación (RF-11): solo se guarda el hash del token, nunca el token en claro
    activation_token_hash = models.CharField(max_length=64, null=True, blank=True, db_index=True)
    activation_expires = models.DateTimeField(null=True, blank=True)

    created = models.DateTimeField(auto_now_add=True, verbose_name='Fecha Creación')
    updated = models.DateTimeField(auto_now=True, verbose_name='Fecha Actualización')

    class Meta:
        verbose_name = 'Usuario'
        verbose_name_plural = 'Usuarios'
        ordering = ['nombre']

    def __str__(self):
        return f"{self.nombre} {self.apellido} ({self.email})"

    # ---------- Activación ----------
    @staticmethod
    def hash_token(token):
        return hashlib.sha256(token.encode('utf-8')).hexdigest()

    def generar_token_activacion(self):
        """Genera un token seguro, guarda su hash y una expiración de 24 h. Devuelve el token en claro."""
        token = secrets.token_urlsafe(32)
        horas = getattr(settings, 'ACTIVATION_TOKEN_HOURS', 24)
        self.activation_token_hash = self.hash_token(token)
        self.activation_expires = timezone.now() + timedelta(hours=horas)
        self.save(update_fields=['activation_token_hash', 'activation_expires', 'updated'])
        return token

    def token_vigente(self):
        return bool(self.activation_expires and timezone.now() <= self.activation_expires)

    # ---------- Reglas de admin ----------
    @property
    def es_admin_activo(self):
        return self.rol == self.ROL_ADMIN and self.state == self.STATE_ACTIVO

    @classmethod
    def admins_activos(cls):
        return cls.objects.filter(rol=cls.ROL_ADMIN, state=cls.STATE_ACTIVO)

    def es_ultimo_admin(self):
        """True si este usuario es el único administrador activo del sistema (RF-15)."""
        if not self.es_admin_activo:
            return False
        return not Usuario.admins_activos().exclude(pk=self.pk).exists()



class MensajeContacto(models.Model):
    """Mensaje enviado desde el formulario público de contacto (HU-07 / RF-05, RF-06)."""
    nombre = models.CharField(max_length=100)
    correo = models.EmailField()
    asunto = models.CharField(max_length=150, blank=True, default='')
    mensaje = models.TextField()
    leido = models.BooleanField(default=False)
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Mensaje de contacto'
        verbose_name_plural = 'Mensajes de contacto'
        ordering = ['-fecha_creacion']

    def __str__(self):
        return f"{self.nombre} <{self.correo}> - {self.fecha_creacion:%Y-%m-%d %H:%M}"
