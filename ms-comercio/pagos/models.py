from django.db import models
from django.utils import timezone


class Pago(models.Model):
    """Transaccion de pago de una orden (HU-13 / HU-14).

    orden_id es texto a proposito: no depende del modelo Orden que esta
    construyendo otro integrante del equipo.
    """

    class Estado(models.TextChoices):
        INICIADO = 'INICIADO'
        CONFIRMADO = 'CONFIRMADO'
        RECHAZADO = 'RECHAZADO'
        ANULADO = 'ANULADO'

    orden_id = models.CharField(max_length=64, unique=True)
    metodo = models.CharField(max_length=20, default='WEBPAY')
    token = models.CharField(max_length=255, unique=True)
    monto = models.PositiveIntegerField()
    moneda = models.CharField(max_length=3, default='CLP')
    estado = models.CharField(max_length=12, choices=Estado.choices, default=Estado.INICIADO)
    detalle = models.JSONField(null=True, blank=True)
    # Permite reintentar la consolidacion de stock si ms-catalogo no respondio.
    inventario_consolidado = models.BooleanField(default=False)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'Pago {self.orden_id} [{self.estado}]'


class CorreoPendiente(models.Model):
    """Cola de correos (outbox) con reintentos y espera creciente (HU-15)."""

    orden_id = models.CharField(max_length=64)
    destinatario = models.EmailField()
    asunto = models.CharField(max_length=200)
    cuerpo = models.TextField()
    enviado = models.BooleanField(default=False)
    intentos = models.PositiveSmallIntegerField(default=0)
    ultimo_error = models.TextField(blank=True, default='')
    proximo_intento = models.DateTimeField(default=timezone.now)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['orden_id', 'destinatario'], name='correo_unico_por_orden'),
        ]

    def __str__(self):
        return f'Correo {self.orden_id} -> {self.destinatario} (enviado={self.enviado})'
