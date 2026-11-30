from django.urls import path

from .views import IniciarPagoView, ResumenView, RetornoWebpayView

urlpatterns = [
    path('pagos/iniciar/', IniciarPagoView.as_view(), name='pagos-iniciar'),
    path('pagos/webpay/retorno/', RetornoWebpayView.as_view(), name='pagos-webpay-retorno'),
    path('pagos/resumen/<str:orden_id>/', ResumenView.as_view(), name='pagos-resumen'),
]
