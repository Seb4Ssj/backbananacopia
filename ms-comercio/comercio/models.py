from django.db import models


class Orden(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE = 'PENDIENTE', 'Pendiente'
        PAGADA = 'PAGADA', 'Pagada'
        CANCELADA = 'CANCELADA', 'Cancelada'

    usuario_id = models.PositiveIntegerField()
    estado = models.CharField(
        max_length=9,
        choices=Estado.choices,
        default=Estado.PENDIENTE,
    )
    total = models.DecimalField(max_digits=12, decimal_places=2)
    creada_en = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'Orden #{self.pk} - {self.estado}'


class DetalleOrden(models.Model):
    orden = models.ForeignKey(
        Orden,
        on_delete=models.CASCADE,
        related_name='detalles',
    )
    producto_id = models.CharField(max_length=255)
    nombre_producto = models.CharField(max_length=255)
    precio_unitario = models.DecimalField(
        max_digits=12,
        decimal_places=2,
    )
    cantidad = models.PositiveIntegerField()
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)

    def __str__(self):
        return f'{self.nombre_producto} ({self.cantidad})'
