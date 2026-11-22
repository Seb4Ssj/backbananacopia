from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from usuarios.models import Usuario

User = get_user_model()
PASSWORD = 'ClaveSegura#2026'


def crear_usuario(email, rol=Usuario.ROL_CLIENTE, state=Usuario.STATE_ACTIVO):
    user = User.objects.create_user(username=email, email=email, password=PASSWORD,
                                    is_active=(state == Usuario.STATE_ACTIVO))
    return Usuario.objects.create(nombre='N', apellido='A', email=email, rol=rol, state=state, user=user)


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class CreacionYActivacionTests(APITestCase):
    """EC-36 / RF-11"""

    def setUp(self):
        self.admin = crear_usuario('admin@test.cl', rol=Usuario.ROL_ADMIN)
        self.client.force_authenticate(self.admin.user)

    def _crear(self, **extra):
        data = {'nombre': 'Ana', 'apellido': 'Pérez', 'email': 'ana@test.cl', **extra}
        return self.client.post(reverse('main_usuarios'), data, format='json')

    def _token_del_correo(self):
        cuerpo = mail.outbox[-1].body
        return cuerpo.split('token=')[1].split()[0]

    def test_admin_crea_usuario_pendiente_y_envia_enlace(self):
        res = self._crear()
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        usuario = Usuario.objects.get(email='ana@test.cl')
        self.assertEqual(usuario.state, Usuario.STATE_PENDIENTE)
        self.assertFalse(usuario.user.is_active)
        self.assertFalse(usuario.user.has_usable_password())
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('/activar-cuenta?token=', mail.outbox[0].body)
        # expira en ~24 h
        restante = usuario.activation_expires - timezone.now()
        self.assertTrue(timedelta(hours=23, minutes=59) < restante <= timedelta(hours=24))
        # no se guarda el token en claro
        self.assertNotEqual(usuario.activation_token_hash, self._token_del_correo())

    def test_no_admin_no_puede_crear(self):
        cliente = crear_usuario('cliente@test.cl')
        self.client.force_authenticate(cliente.user)
        self.assertEqual(self._crear().status_code, status.HTTP_403_FORBIDDEN)

    def test_anonimo_no_puede_crear_ni_listar(self):
        self.client.force_authenticate(None)
        self.assertEqual(self._crear().status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(self.client.get(reverse('main_usuarios')).status_code, status.HTTP_401_UNAUTHORIZED)

    def test_email_duplicado(self):
        self._crear()
        self.assertEqual(self._crear(email='ANA@test.cl').status_code, status.HTTP_400_BAD_REQUEST)

    def test_activacion_exitosa_y_token_de_un_solo_uso(self):
        self._crear()
        token = self._token_del_correo()
        self.client.force_authenticate(None)
        datos = {'token': token, 'password': PASSWORD, 'password_confirm': PASSWORD}
        res = self.client.post(reverse('usuario_activar'), datos, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        usuario = Usuario.objects.get(email='ana@test.cl')
        self.assertEqual(usuario.state, Usuario.STATE_ACTIVO)
        self.assertTrue(usuario.user.is_active)
        self.assertTrue(usuario.user.check_password(PASSWORD))

        # puede iniciar sesión
        login = self.client.post(reverse('token_obtain_pair'),
                                 {'username': 'ana@test.cl', 'password': PASSWORD}, format='json')
        self.assertEqual(login.status_code, status.HTTP_200_OK)

        # reutilizar el enlace falla
        res = self.client.post(reverse('usuario_activar'), datos, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_enlace_expirado(self):
        self._crear()
        token = self._token_del_correo()
        Usuario.objects.filter(email='ana@test.cl').update(
            activation_expires=timezone.now() - timedelta(minutes=1))
        res = self.client.post(reverse('usuario_activar'),
                               {'token': token, 'password': PASSWORD, 'password_confirm': PASSWORD},
                               format='json')
        self.assertEqual(res.status_code, status.HTTP_410_GONE)
        self.assertEqual(Usuario.objects.get(email='ana@test.cl').state, Usuario.STATE_PENDIENTE)

    def test_token_invalido(self):
        res = self.client.post(reverse('usuario_activar'),
                               {'token': 'falso', 'password': PASSWORD, 'password_confirm': PASSWORD},
                               format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_reenviar_invalida_enlace_anterior(self):
        self._crear()
        viejo = self._token_del_correo()
        usuario = Usuario.objects.get(email='ana@test.cl')
        res = self.client.post(reverse('usuario_reenviar_activacion', args=[usuario.pk]))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        nuevo = self._token_del_correo()
        self.assertNotEqual(viejo, nuevo)
        res = self.client.post(reverse('usuario_activar'),
                               {'token': viejo, 'password': PASSWORD, 'password_confirm': PASSWORD},
                               format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_registro_publico_siempre_crea_cliente_y_permite_activar(self):
        self.client.force_authenticate(None)
        res = self.client.post(reverse('auth_registro'), {
            'nombre': 'Luis',
            'apellido': 'Soto',
            'email': 'luis@test.cl',
            'rol': Usuario.ROL_ADMIN,  # debe ignorarse y quedar CLIENTE
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)

        usuario = Usuario.objects.get(email='luis@test.cl')
        self.assertEqual(usuario.rol, Usuario.ROL_CLIENTE)
        self.assertEqual(usuario.state, Usuario.STATE_PENDIENTE)
        self.assertEqual(len(mail.outbox), 1)

        token = self._token_del_correo()
        act = self.client.post(reverse('usuario_activar'),
                               {'token': token, 'password': PASSWORD, 'password_confirm': PASSWORD},
                               format='json')
        self.assertEqual(act.status_code, status.HTTP_200_OK)
        usuario.refresh_from_db()
        self.assertEqual(usuario.state, Usuario.STATE_ACTIVO)

    def test_registro_publico_email_duplicado(self):
        self.client.force_authenticate(None)
        res = self.client.post(reverse('auth_registro'), {
            'nombre': 'X', 'apellido': 'Y', 'email': 'admin@test.cl',
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_auth_me_devuelve_perfil_y_superuser(self):
        res = self.client.get(reverse('auth_me'))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['email'], 'admin@test.cl')
        self.assertEqual(res.data['rol'], Usuario.ROL_ADMIN)

        su = User.objects.create_superuser('root2', 'root2@test.cl', PASSWORD)
        self.client.force_authenticate(su)
        res_su = self.client.get(reverse('auth_me'))
        self.assertEqual(res_su.status_code, status.HTTP_200_OK)
        self.assertEqual(res_su.data['rol'], Usuario.ROL_ADMIN)


class EdicionYBloqueoTests(APITestCase):
    """EC-37 / RF-13, RF-14, RF-15"""

    def setUp(self):
        self.admin = crear_usuario('admin@test.cl', rol=Usuario.ROL_ADMIN)
        self.cliente = crear_usuario('cliente@test.cl')
        self.client.force_authenticate(self.admin.user)

    # RF-13
    def test_admin_edita_otro_usuario(self):
        res = self.client.patch(reverse('usuario_actualiza', args=[self.cliente.pk]),
                                {'nombre': 'Nuevo', 'email': 'nuevo@test.cl'}, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.cliente.refresh_from_db()
        self.assertEqual(self.cliente.nombre, 'Nuevo')
        self.assertEqual(self.cliente.user.username, 'nuevo@test.cl')

    def test_edicion_no_cambia_estado(self):
        self.client.patch(reverse('usuario_actualiza', args=[self.cliente.pk]),
                          {'state': 'Bloqueado'}, format='json')
        self.cliente.refresh_from_db()
        self.assertEqual(self.cliente.state, Usuario.STATE_ACTIVO)

    def test_no_admin_no_puede_editar(self):
        self.client.force_authenticate(self.cliente.user)
        res = self.client.patch(reverse('usuario_actualiza', args=[self.admin.pk]),
                                {'nombre': 'X'}, format='json')
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    def test_no_quitar_rol_al_ultimo_admin(self):
        res = self.client.patch(reverse('usuario_actualiza', args=[self.admin.pk]),
                                {'rol': Usuario.ROL_CLIENTE}, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.rol, Usuario.ROL_ADMIN)

    def test_quitar_rol_si_hay_otro_admin(self):
        crear_usuario('admin2@test.cl', rol=Usuario.ROL_ADMIN)
        res = self.client.patch(reverse('usuario_actualiza', args=[self.admin.pk]),
                                {'rol': Usuario.ROL_CLIENTE}, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)

    # RF-14
    def test_bloquear_y_desbloquear(self):
        res = self.client.post(reverse('usuario_bloquea', args=[self.cliente.pk]))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.cliente.refresh_from_db()
        self.assertEqual(self.cliente.state, Usuario.STATE_BLOQUEADO)
        self.assertFalse(self.cliente.user.is_active)

        # bloqueado no puede iniciar sesión
        self.client.force_authenticate(None)
        login = self.client.post(reverse('token_obtain_pair'),
                                 {'username': 'cliente@test.cl', 'password': PASSWORD}, format='json')
        self.assertEqual(login.status_code, status.HTTP_401_UNAUTHORIZED)

        self.client.force_authenticate(self.admin.user)
        res = self.client.post(reverse('usuario_desbloquea', args=[self.cliente.pk]))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.cliente.refresh_from_db()
        self.assertEqual(self.cliente.state, Usuario.STATE_ACTIVO)
        self.assertTrue(self.cliente.user.is_active)

    def test_desbloquear_no_bloqueado(self):
        res = self.client.post(reverse('usuario_desbloquea', args=[self.cliente.pk]))
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_desbloquear_pendiente_vuelve_a_pendiente(self):
        pendiente = crear_usuario('pend@test.cl', state=Usuario.STATE_PENDIENTE)
        pendiente.user.set_unusable_password()
        pendiente.user.save()
        self.client.post(reverse('usuario_bloquea', args=[pendiente.pk]))
        self.client.post(reverse('usuario_desbloquea', args=[pendiente.pk]))
        pendiente.refresh_from_db()
        self.assertEqual(pendiente.state, Usuario.STATE_PENDIENTE)
        self.assertFalse(pendiente.user.is_active)

    def test_no_admin_no_puede_bloquear(self):
        self.client.force_authenticate(self.cliente.user)
        res = self.client.post(reverse('usuario_bloquea', args=[self.admin.pk]))
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_no_puede_bloquearse_a_si_mismo(self):
        res = self.client.post(reverse('usuario_bloquea', args=[self.admin.pk]))
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    # RF-15
    def test_no_bloquear_ultimo_admin(self):
        superuser = User.objects.create_superuser('root', 'root@test.cl', PASSWORD)
        self.client.force_authenticate(superuser)
        res = self.client.post(reverse('usuario_bloquea', args=[self.admin.pk]))
        self.assertEqual(res.status_code, status.HTTP_409_CONFLICT)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.state, Usuario.STATE_ACTIVO)

    def test_bloquear_admin_si_hay_otro(self):
        admin2 = crear_usuario('admin2@test.cl', rol=Usuario.ROL_ADMIN)
        res = self.client.post(reverse('usuario_bloquea', args=[admin2.pk]))
        self.assertEqual(res.status_code, status.HTTP_200_OK)

    def test_no_eliminar_ultimo_admin(self):
        superuser = User.objects.create_superuser('root', 'root@test.cl', PASSWORD)
        self.client.force_authenticate(superuser)
        res = self.client.delete(reverse('usuario_elimina', args=[self.admin.pk]))
        self.assertEqual(res.status_code, status.HTTP_409_CONFLICT)
        self.assertTrue(Usuario.objects.filter(pk=self.admin.pk).exists())

    def test_usuario_inexistente(self):
        res = self.client.post(reverse('usuario_bloquea', args=[9999]))
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)
