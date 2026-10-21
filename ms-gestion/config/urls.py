from django.contrib import admin
from django.urls import path, include
from usuarios.urls import usuarios_urlpatterns

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include(usuarios_urlpatterns)),
]
