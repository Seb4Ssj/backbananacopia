from django.urls import path
from usuarios.views import (
    main_usuarios,
    usuario_ver,
    usuario_actualiza,
    usuario_bloquea,
    usuario_elimina
)

# Cambiamos urlpatterns por usuarios_urlpatterns para que coincida con lo que pide el config/urls.py
usuarios_urlpatterns = [
    path('usuarios/', main_usuarios, name='main_usuarios'),
    path('usuarios/<int:usuario_id>/', usuario_ver, name='usuario_ver'),
    path('usuarios/<int:usuario_id>/actualiza/', usuario_actualiza, name='usuario_actualiza'),
    path('usuarios/<int:usuario_id>/bloquea/', usuario_bloquea, name='usuario_bloquea'),
    path('usuarios/<int:usuario_id>/elimina/', usuario_elimina, name='usuario_elimina'),
]