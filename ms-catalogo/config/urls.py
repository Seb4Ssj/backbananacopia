from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from reservas.urls import urlpatterns as reservas_urlpatterns

urlpatterns = [
    path('admin/', admin.site.urls),

    # Swagger / OpenAPI
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),

    # Catalogo e inventario: /api/v1/...
    path('api/v1/', include('productos.urls')),

    # Reservas de stock (Bastian): /api/reservas/...
    path('api/reservas/', include(reservas_urlpatterns)),
]