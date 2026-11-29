from django.urls import path

from .views import iniciar_checkout_view


urlpatterns = [
    path('checkout/', iniciar_checkout_view, name='iniciar_checkout'),
]
