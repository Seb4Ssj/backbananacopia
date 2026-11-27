from django.urls import path

from contenidos.views import (
    admin_tema,
    contenido_seccion,
    contenidos_listar,
    tema_activo,
)

urlpatterns = [
    path('tema-activo/', tema_activo, name='tema_activo'),
    path('admin/tema/', admin_tema, name='admin_tema'),
    path('contenidos/', contenidos_listar, name='contenidos_listar'),
    path('contenidos/<str:seccion>/', contenido_seccion, name='contenido_seccion'),
]
