from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

urlpatterns = [
    path('admin/', admin.site.urls),

    # Swagger / OpenAPI
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),

    # Rutas de carrito
    path('api/v1/', include('carrito.urls')),

    # Rutas de pagos: /api/v1/pagos/...
    path('api/v1/', include('pagos.urls')),

    # Ordenes y checkout (Bastian): /api/comercio/...
    path('api/comercio/', include('comercio.urls')),
]