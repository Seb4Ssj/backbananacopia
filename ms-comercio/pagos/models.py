from django.db import models
from django.utils import timezone


class Pago(models.Model):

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
    cliente_email = models.EmailField(blank=True, default='')
    estado = models.CharField(max_length=12, choices=Estado.choices, default=Estado.INICIADO)
    detalle = models.JSONField(null=True, blank=True)
    # Permite reintentar la consolidacion de stock si ms-catalogo no respondio.
    inventario_consolidado = models.BooleanField(default=False)
    # Pago cobrado pero la reserva vencio o no hay stock: lo resuelve una persona.
    requiere_revision = models.BooleanField(default=False)
    motivo_revision = models.CharField(max_length=255, blank=True, default='')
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