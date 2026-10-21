from django.urls import path
from usuarios import views

usuarios_urlpatterns = [
    path('main_usuarios/', views.main_usuarios, name='main_usuarios'),
    path('usuario_ver/<usuario_id>/', views.usuario_ver, name='usuario_ver'),
    path('usuario_actualiza/<usuario_id>/', views.usuario_actualiza, name='usuario_actualiza'),
    path('usuario_bloquea/<usuario_id>/', views.usuario_bloquea, name='usuario_bloquea'),
    path('usuario_elimina/<usuario_id>/', views.usuario_elimina, name='usuario_elimina'),
]