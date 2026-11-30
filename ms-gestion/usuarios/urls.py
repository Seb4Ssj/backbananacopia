from django.urls import path
from usuarios.views import (
    auth_me,
    admin_contacto_lista,
    admin_usuarios_importar_csv,
    auth_registro,
    contacto_enviar,
    main_usuarios,
    usuario_activar,
    usuario_reenviar_activacion,
    usuario_ver,
    usuario_actualiza,
    usuario_bloquea,
    usuario_desbloquea,
    usuario_elimina,
)

usuarios_urlpatterns = [
    path('auth/me/', auth_me, name='auth_me'),
    path('auth/registro/', auth_registro, name='auth_registro'),
    path('usuarios/', main_usuarios, name='main_usuarios'),
    path('usuarios/activar/', usuario_activar, name='usuario_activar'),
    path('usuarios/<int:usuario_id>/', usuario_ver, name='usuario_ver'),
    path('usuarios/<int:usuario_id>/actualiza/', usuario_actualiza, name='usuario_actualiza'),
    path('usuarios/<int:usuario_id>/bloquea/', usuario_bloquea, name='usuario_bloquea'),
    path('usuarios/<int:usuario_id>/desbloquea/', usuario_desbloquea, name='usuario_desbloquea'),
    path('usuarios/<int:usuario_id>/reenviar-activacion/', usuario_reenviar_activacion,
         name='usuario_reenviar_activacion'),
    path('usuarios/<int:usuario_id>/elimina/', usuario_elimina, name='usuario_elimina'),
    path('contacto/', contacto_enviar, name='contacto_enviar'),
    path('admin/contacto/', admin_contacto_lista, name='admin_contacto_lista'),
    path('admin/usuarios/importar-csv/', admin_usuarios_importar_csv, name='admin_usuarios_importar_csv'),
]

urlpatterns = usuarios_urlpatterns
