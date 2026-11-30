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

    def test_tema_activo_publico_devuelve_uatech_clasico_por_defecto(self):
        res = self.client.get(reverse('tema_activo'))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data, {'tema': 'uatech-clasico'})

    def test_tema_antiguo_en_bd_hace_fallback_a_uatech_clasico(self):
        ConfiguracionTema.objects.create(pk=1, tema='claro')
        res = self.client.get(reverse('tema_activo'))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data, {'tema': 'uatech-clasico'})

    def test_admin_cambia_tema_y_persiste(self):
        self.client.force_authenticate(self.admin.user)
        res = self.client.patch(reverse('admin_tema'), {'tema': 'circuito-nocturno'}, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['tema'], 'circuito-nocturno')
        self.assertEqual(ConfiguracionTema.obtener_actual().tema, 'circuito-nocturno')

        self.client.force_authenticate(None)
        res_pub = self.client.get(reverse('tema_activo'))
        self.assertEqual(res_pub.data['tema'], 'circuito-nocturno')

    def test_tema_invalido_o_antiguo_rechazado(self):
        self.client.force_authenticate(self.admin.user)
        for invalido in ('morado', 'claro', 'oscuro', 'azul', 'verde'):
            res = self.client.patch(reverse('admin_tema'), {'tema': invalido}, format='json')
            self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cliente_y_anonimo_no_pueden_cambiar_tema(self):
        res_anon = self.client.patch(reverse('admin_tema'), {'tema': 'acero-cian'}, format='json')
        self.assertEqual(res_anon.status_code, status.HTTP_401_UNAUTHORIZED)

        self.client.force_authenticate(self.cliente.user)
        res_cli = self.client.patch(reverse('admin_tema'), {'tema': 'acero-cian'}, format='json')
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


    def test_logo_url_por_defecto_actualizable_y_opcional(self):
        # Valor por defecto servido públicamente
        res_pub = self.client.get(reverse('contenidos_listar'))
        self.assertEqual(res_pub.status_code, status.HTTP_200_OK)
        self.assertEqual(
            res_pub.data['inicio']['logo_url'],
            'https://i.postimg.cc/brrLQTrR/bbe4ce6e-6b6d-4a7e-ba0c-cca51828d847.webp',
        )

        # Admin puede dejarlo vacío (opcional)
        self.client.force_authenticate(self.admin.user)
        res_vacio = self.client.patch(
            reverse('contenido_seccion', args=['inicio']),
            {'logo_url': ''},
            format='json',
        )
        self.assertEqual(res_vacio.status_code, status.HTTP_200_OK)
        self.assertEqual(res_vacio.data['data']['logo_url'], '')

        # URL inválida es rechazada
        res_bad = self.client.patch(
            reverse('contenido_seccion', args=['inicio']),
            {'logo_url': 'no-es-url'},
            format='json',
        )
        self.assertEqual(res_bad.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('logo_url', res_bad.data)
