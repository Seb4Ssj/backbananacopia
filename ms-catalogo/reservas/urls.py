from django.urls import path
from reservas.views import (
    consolidar_reserva,
    crear_reserva,
    liberar_reserva,
    reservas_estado,
)


urlpatterns = [
    path('', crear_reserva, name='crear_reserva'),
    path('estado/', reservas_estado, name='reservas_estado'),
    path('liberar/', liberar_reserva, name='liberar_reserva'),
    path('consolidar/', consolidar_reserva, name='consolidar_reserva'),
]
