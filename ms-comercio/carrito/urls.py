from django.urls import path
from .views import CalcularCarritoView, FusionarCarritoView

urlpatterns = [
    path('carrito/calcular/', CalcularCarritoView.as_view(), name='carrito-calcular'),
    path('carrito/fusionar/', FusionarCarritoView.as_view(), name='carrito-fusionar'),
]