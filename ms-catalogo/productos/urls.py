from django.urls import path
from productos.consolidacion import inventario_consolidar
from productos.views import (
    admin_productos_detalle,
    admin_productos_estado,
    admin_productos_lista,
    admin_productos_movimientos,
    admin_productos_stock,
    productos_publicos_detalle,
    productos_publicos_lista,
)

urlpatterns = [
    # Catálogo público (RF-20, RF-21)
    path('productos/', productos_publicos_lista, name='productos_publicos_lista'),
    path('productos/<str:id>/', productos_publicos_detalle, name='productos_publicos_detalle'),

    # Administración de productos (RF-16, RF-17, RF-18, RF-19)
    path('admin/productos/', admin_productos_lista, name='admin_productos_lista'),
    path('admin/productos/movimientos/', admin_productos_movimientos, name='admin_productos_movimientos'),
    path('admin/productos/<str:id>/', admin_productos_detalle, name='admin_productos_detalle'),
    path('admin/productos/<str:id>/estado/', admin_productos_estado, name='admin_productos_estado'),
    path('admin/productos/<str:id>/stock/', admin_productos_stock, name='admin_productos_stock'),

    # Uso interno entre microservicios (HU-15)
    path('inventario/consolidar/', inventario_consolidar, name='inventario_consolidar'),
]