from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from contenidos.models import ConfiguracionTema, ContenidoSeccion, DEFAULTS_CONTENIDO
from usuarios.models import Usuario

User = get_user_model()
PASSWORD = 'ClaveSegura#2026'


def crear_usuario(email, rol=Usuario.ROL_CLIENTE, state=Usuario.STATE_ACTIVO):
    user = User.objects.create_user(
        username=email,
        email=email,
        password=PASSWORD,
        is_active=(state == Usuario.STATE_ACTIVO),
    )
    return Usuario.objects.create(nombre='N', apellido='A', email=email, rol=rol, state=state, user=user)


class TemaVisualTests(APITestCase):
    def setUp(self):
        self.admin = crear_usuario('admin@test.cl', rol=Usuario.ROL_ADMIN)
        self.cliente = crear_usuario('cliente@test.cl', rol=Usuario.ROL_CLIENTE)

    def test_tema_activo_publico_devuelve_claro_por_defecto(self):
        res = self.client.get(reverse('tema_activo'))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data, {'tema': 'claro'})

    def test_admin_cambia_tema_y_persiste(self):
        self.client.force_authenticate(self.admin.user)
        res = self.client.patch(reverse('admin_tema'), {'tema': 'oscuro'}, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['tema'], 'oscuro')
        self.assertEqual(ConfiguracionTema.obtener_actual().tema, 'oscuro')

        self.client.force_authenticate(None)
        res_pub = self.client.get(reverse('tema_activo'))
        self.assertEqual(res_pub.data['tema'], 'oscuro')

    def test_tema_invalido_rechazado(self):
        self.client.force_authenticate(self.admin.user)
        res = self.client.patch(reverse('admin_tema'), {'tema': 'morado'}, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cliente_y_anonimo_no_pueden_cambiar_tema(self):
        res_anon = self.client.patch(reverse('admin_tema'), {'tema': 'azul'}, format='json')
        self.assertEqual(res_anon.status_code, status.HTTP_401_UNAUTHORIZED)

        self.client.force_authenticate(self.cliente.user)
        res_cli = self.client.patch(reverse('admin_tema'), {'tema': 'azul'}, format='json')
        self.assertEqual(res_cli.status_code, status.HTTP_403_FORBIDDEN)


class ContenidosTests(APITestCase):
    def setUp(self):
        self.admin = crear_usuario('admin@test.cl', rol=Usuario.ROL_ADMIN)
        self.cliente = crear_usuario('cliente@test.cl', rol=Usuario.ROL_CLIENTE)

    def test_listar_contenidos_publico_devuelve_secciones_por_defecto(self):
        res = self.client.get(reverse('contenidos_listar'))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(set(res.data.keys()), {'inicio', 'quienes', 'contacto'})
        self.assertEqual(res.data['inicio']['heroTitulo'], DEFAULTS_CONTENIDO['inicio']['heroTitulo'])

    def test_admin_actualiza_inicio_y_quienes_y_persiste(self):
        self.client.force_authenticate(self.admin.user)
        nuevo_inicio = {
            **DEFAULTS_CONTENIDO['inicio'],
            'heroTitulo': 'Nuevo Título BananaScript',
            'promoTexto': '',
        }
        res = self.client.put(reverse('contenido_seccion', args=['inicio']), nuevo_inicio, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['data']['heroTitulo'], 'Nuevo Título BananaScript')

        res_patch = self.client.patch(
            reverse('contenido_seccion', args=['quienes']),
            {'titulo': 'Equipo BananaScript'},
            format='json',
        )
        self.assertEqual(res_patch.status_code, status.HTTP_200_OK)

        self.client.force_authenticate(None)
        todo = self.client.get(reverse('contenidos_listar')).data
        self.assertEqual(todo['inicio']['heroTitulo'], 'Nuevo Título BananaScript')
        self.assertEqual(todo['quienes']['titulo'], 'Equipo BananaScript')

    def test_validaciones_no_sobrescriben_contenido_existente(self):
        self.client.force_authenticate(self.admin.user)
        res = self.client.patch(
            reverse('contenido_seccion', args=['inicio']),
            {'bannerImagen': 'no-es-url', 'ctaEnlace': 'ftp://invalido'},
            format='json',
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('bannerImagen', res.data)
        self.assertIn('ctaEnlace', res.data)
        self.assertFalse(ContenidoSeccion.objects.filter(seccion='inicio').exists())

    def test_seccion_inexistente_devuelve_404(self):
        res = self.client.get(reverse('contenido_seccion', args=['otra']))
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    def test_no_admin_no_puede_editar_contenido(self):
        res_anon = self.client.patch(
            reverse('contenido_seccion', args=['inicio']),
            {'heroTitulo': 'Hack'},
            format='json',
        )
        self.assertEqual(res_anon.status_code, status.HTTP_401_UNAUTHORIZED)

        self.client.force_authenticate(self.cliente.user)
        res_cli = self.client.patch(
            reverse('contenido_seccion', args=['inicio']),
            {'heroTitulo': 'Hack'},
            format='json',
        )
        self.assertEqual(res_cli.status_code, status.HTTP_403_FORBIDDEN)
