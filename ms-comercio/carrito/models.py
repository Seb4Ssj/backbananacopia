from django.db import models

class CarritoUsuario(models.Model):
    usuario_id = models.CharField(max_length=128, unique=True, db_index=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"CarritoUsuario({self.usuario_id})"

class ItemCarritoUsuario(models.Model):
    carrito = models.ForeignKey(
        CarritoUsuario,
        on_delete=models.CASCADE,
        related_name='items',
    )
    producto_id = models.CharField(max_length=128)
    cantidad = models.PositiveIntegerField(default=1)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('carrito', 'producto_id')
        ordering = ['id']

    def __str__(self):
        return f"{self.producto_id} x{self.cantidad}"