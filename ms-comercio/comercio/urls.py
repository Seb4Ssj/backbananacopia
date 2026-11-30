from django.urls import path

from .views import cerrar_orden_view, iniciar_checkout_view


urlpatterns = [
    path('checkout/', iniciar_checkout_view, name='iniciar_checkout'),
    path(
        'ordenes/<int:orden_id>/cerrar/',
        cerrar_orden_view,
        name='cerrar_orden',
    ),
]
