import json
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from usuarios.models import MensajeContacto, Usuario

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



@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class ImportacionCsvTests(APITestCase):
    """HU-05 / RF-12"""

    CABECERA = 'nombre,apellido,email,rol\n'

    def setUp(self):
        self.admin = crear_usuario('admin@test.cl', rol=Usuario.ROL_ADMIN)
        self.client.force_authenticate(self.admin.user)
        self.url = reverse('admin_usuarios_importar_csv')

    def _archivo(self, contenido, nombre='usuarios.csv'):
        datos = contenido if isinstance(contenido, bytes) else contenido.encode('utf-8')
        return SimpleUploadedFile(nombre, datos, content_type='text/csv')

    def _post(self, contenido, campo='archivo'):
        return self.client.post(self.url, {campo: self._archivo(contenido)}, format='multipart')

    # ---- Acceso ----
    def test_anonimo_recibe_401(self):
        self.client.force_authenticate(None)
        res = self._post(self.CABECERA + 'Ana,Pérez,ana@test.cl,CLIENTE\n')
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_no_admin_recibe_403(self):
        cliente = crear_usuario('cliente@test.cl')
        self.client.force_authenticate(cliente.user)
        res = self._post(self.CABECERA + 'Ana,Pérez,ana@test.cl,CLIENTE\n')
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(Usuario.objects.filter(email='ana@test.cl').exists())

    # ---- Archivo inválido ----
    def test_sin_archivo(self):
        res = self.client.post(self.url, {}, format='multipart')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_archivo_vacio(self):
        self.assertEqual(self._post(b'').status_code, status.HTTP_400_BAD_REQUEST)

    def test_solo_cabecera(self):
        res = self._post(self.CABECERA)
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('filas de datos', res.data['error'])

    def test_no_utf8(self):
        contenido = (self.CABECERA + 'José,Pérez,jose@test.cl,CLIENTE\n').encode('latin-1')
        res = self._post(contenido)
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('UTF-8', res.data['error'])

    def test_faltan_columnas_requeridas(self):
        res = self._post('nombre,email\nAna,ana@test.cl\n')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('apellido', res.data['error'])

    def test_archivo_mayor_a_1mb(self):
        res = self._post(b'a' * (1024 * 1024 + 1))
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('1 MB', res.data['error'])

    # ---- Límite de filas ----
    def test_mas_de_200_filas(self):
        filas = ''.join(f'N{i},A{i},u{i}@test.cl,CLIENTE\n' for i in range(201))
        res = self._post(self.CABECERA + filas)
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('200', res.data['error'])
        self.assertFalse(Usuario.objects.filter(email__startswith='u0@').exists())
        self.assertEqual(Usuario.objects.count(), 1)  # solo el admin

    def test_exactamente_200_filas(self):
        filas = ''.join(f'N{i},A{i},u{i}@test.cl,CLIENTE\n' for i in range(200))
        res = self._post(self.CABECERA + filas)
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['creados'], 200)
        self.assertEqual(res.data['errores'], 0)

    # ---- Importación mixta ----
    def test_importacion_mixta(self):
        crear_usuario('existente@test.cl')
        User.objects.create_user('huerfano@test.cl', 'huerfano@test.cl', PASSWORD)
        contenido = (
            self.CABECERA
            + 'Ana,Pérez,ANA@test.cl,client\n'          # rol 'CLIENT' (inválido): error, no se crea
            + 'Luis,Soto,luis@test.cl,\n'                # válida, rol vacío -> CLIENTE
            + 'Eva,Mora,eva@test.cl,ADMIN\n'             # válida, ADMIN
            + 'Mal,Correo,no-es-email,CLIENTE\n'         # email inválido
            + 'Rol,Malo,rolmalo@test.cl,SUPERJEFE\n'     # rol inválido
            + 'Dup,Archivo,luis@test.cl,CLIENTE\n'       # duplicada dentro del archivo
            + 'Dup,Base,existente@test.cl,CLIENTE\n'     # duplicada contra la BD
            + 'Hue,Rfano,huerfano@test.cl,CLIENTE\n'     # cuenta auth huérfana
            + ',,,\n'                                    # fila vacía: se omite
        )
        res = self._post(contenido)
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['total_filas'], 8)
        self.assertEqual(res.data['creados'], 2)  # luis, eva
        self.assertEqual(res.data['errores'], 6)

        por_email = {}
        for r in res.data['resultados']:
            por_email.setdefault(r['email'], []).append(r)
        self.assertEqual([r['estado'] for r in por_email['luis@test.cl']], ['creado', 'error'])
        self.assertEqual(por_email['eva@test.cl'][0]['estado'], 'creado')
        self.assertIn('email', por_email['no-es-email'][0]['errores'])
        self.assertIn('rol', por_email['rolmalo@test.cl'][0]['errores'])
        self.assertEqual(por_email['existente@test.cl'][0]['estado'], 'error')
        self.assertEqual(por_email['huerfano@test.cl'][0]['estado'], 'error')
        # "ana" con rol 'client' normalizado a 'CLIENT' es inválido
        self.assertEqual(por_email['ana@test.cl'][0]['estado'], 'error')

        # numeración: línea del CSV (cabecera = 1)
        self.assertEqual(res.data['resultados'][0]['fila'], 2)

        # solo se crearon los válidos
        self.assertEqual(Usuario.objects.filter(email__in=['luis@test.cl', 'eva@test.cl']).count(), 2)
        self.assertFalse(Usuario.objects.filter(email='ana@test.cl').exists())
        self.assertEqual(Usuario.objects.get(email='luis@test.cl').rol, Usuario.ROL_CLIENTE)
        self.assertEqual(Usuario.objects.get(email='eva@test.cl').rol, Usuario.ROL_ADMIN)

    def test_usuarios_creados_pendientes_con_token_de_24h(self):
        res = self._post(self.CABECERA + 'Ana,Pérez,ana@test.cl,CLIENTE\n')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        fila = res.data['resultados'][0]
        self.assertEqual(fila['estado'], 'creado')
        self.assertIsNone(fila['advertencia'])

        usuario = Usuario.objects.get(email='ana@test.cl')
        self.assertEqual(usuario.state, Usuario.STATE_PENDIENTE)
        self.assertFalse(usuario.user.is_active)
        self.assertFalse(usuario.user.has_usable_password())
        restante = usuario.activation_expires - timezone.now()
        self.assertTrue(timedelta(hours=23, minutes=59) < restante <= timedelta(hours=24))

        # el enlace devuelto contiene el token en claro; en BD solo está el hash
        self.assertIn('/activar-cuenta?token=', fila['enlace_activacion'])
        token = fila['enlace_activacion'].split('token=')[1]
        self.assertNotEqual(usuario.activation_token_hash, token)
        self.assertEqual(usuario.activation_token_hash, Usuario.hash_token(token))
        self.assertEqual(len(mail.outbox), 1)

        # el enlace permite activar la cuenta
        self.client.force_authenticate(None)
        act = self.client.post(reverse('usuario_activar'),
                               {'token': token, 'password': PASSWORD, 'password_confirm': PASSWORD},
                               format='json')
        self.assertEqual(act.status_code, status.HTTP_200_OK)

    def test_respuesta_no_expone_contrasenas(self):
        res = self._post(self.CABECERA + 'Ana,Pérez,ana@test.cl,CLIENTE\nMal,X,mal,CLIENTE\n')
        cuerpo = json.dumps(res.data).lower()
        self.assertNotIn('password', cuerpo)
        self.assertNotIn('contraseña', cuerpo)
        self.assertNotIn(PASSWORD.lower(), cuerpo)

    # ---- Correo fallido ----
    def test_fallo_de_correo_no_detiene_el_lote(self):
        contenido = (self.CABECERA + 'Ana,Pérez,ana@test.cl,CLIENTE\nLuis,Soto,luis@test.cl,CLIENTE\n')
        with patch('usuarios.views.enviar_correo_activacion', side_effect=Exception('smtp caido')):
            res = self._post(contenido)
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['creados'], 2)
        for fila in res.data['resultados']:
            self.assertEqual(fila['estado'], 'creado')
            self.assertIn('correo', fila['advertencia'])
            self.assertIn('token=', fila['enlace_activacion'])
        self.assertNotIn('smtp caido', json.dumps(res.data))
        self.assertEqual(Usuario.objects.filter(state=Usuario.STATE_PENDIENTE).count(), 2)

    # ---- Formatos ----
    def test_alias_file_bom_mayusculas_y_punto_y_coma(self):
        contenido = '\ufeffNombre;APELLIDO;Email\nAna;Pérez;ana@test.cl\n'
        res = self._post(contenido, campo='file')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['creados'], 1)
        self.assertEqual(Usuario.objects.get(email='ana@test.cl').rol, Usuario.ROL_CLIENTE)

    def test_sin_columna_rol_usa_cliente(self):
        res = self._post('nombre,apellido,email\nAna,Pérez,ana@test.cl\n')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Usuario.objects.get(email='ana@test.cl').rol, Usuario.ROL_CLIENTE)

    def test_todas_las_filas_con_error_devuelve_200(self):
        res = self._post(self.CABECERA + 'Mal,Correo,no-es-email,CLIENTE\n')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['creados'], 0)
        self.assertEqual(res.data['errores'], 1)



class ContactoTests(APITestCase):
    """HU-07 / RF-05 y RF-06"""

    def setUp(self):
        self.admin = crear_usuario('admin@test.cl', rol=Usuario.ROL_ADMIN)
        self.cliente = crear_usuario('cliente@test.cl', rol=Usuario.ROL_CLIENTE)
        self.url_publica = reverse('contacto_enviar')
        self.url_admin = reverse('admin_contacto_lista')

    def test_envio_publico_valido_crea_mensaje(self):
        res = self.client.post(self.url_publica, {
            'nombre': 'Camila Rojas',
            'correo': 'camila@test.cl',
            'asunto': 'Consulta de stock',
            'mensaje': 'Hola, quisiera saber si tienen stock del ESP32.',
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(MensajeContacto.objects.count(), 1)
        m = MensajeContacto.objects.first()
        self.assertEqual(m.nombre, 'Camila Rojas')
        self.assertEqual(m.correo, 'camila@test.cl')
        self.assertEqual(m.asunto, 'Consulta de stock')
        self.assertFalse(m.leido)

    def test_envio_publico_acepta_alias_contenido_y_no_permite_forzar_leido(self):
        res = self.client.post(self.url_publica, {
            'nombre': 'Luis Soto',
            'correo': 'luis@test.cl',
            'contenido': 'Mensaje enviado usando el alias contenido del front.',
            'leido': True,
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        m = MensajeContacto.objects.get(correo='luis@test.cl')
        self.assertEqual(m.mensaje, 'Mensaje enviado usando el alias contenido del front.')
        self.assertFalse(m.leido)

    def test_validaciones_rechazan_datos_invalidos_sin_crear_registro(self):
        res = self.client.post(self.url_publica, {
            'nombre': 'A',
            'correo': 'correo-invalido',
            'mensaje': 'muy corto',
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('nombre', res.data)
        self.assertIn('correo', res.data)
        self.assertIn('mensaje', res.data)
        self.assertEqual(MensajeContacto.objects.count(), 0)

    def test_validaciones_rechazan_mensaje_vacio_y_limites_maximos(self):
        res_vacio = self.client.post(self.url_publica, {
            'nombre': 'Ana Pérez',
            'correo': 'ana@test.cl',
        }, format='json')
        self.assertEqual(res_vacio.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('mensaje', res_vacio.data)

        res_largo = self.client.post(self.url_publica, {
            'nombre': 'N' * 101,
            'correo': 'ana@test.cl',
            'mensaje': 'x' * 2001,
        }, format='json')
        self.assertEqual(res_largo.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('nombre', res_largo.data)
        self.assertIn('mensaje', res_largo.data)
        self.assertEqual(MensajeContacto.objects.count(), 0)

    def test_admin_contacto_rechaza_anonimo_y_cliente(self):
        self.assertEqual(self.client.get(self.url_admin).status_code, status.HTTP_401_UNAUTHORIZED)

        self.client.force_authenticate(self.cliente.user)
        self.assertEqual(self.client.get(self.url_admin).status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_lista_mensajes_del_mas_reciente_al_mas_antiguo(self):
        m1 = MensajeContacto.objects.create(
            nombre='Primero', correo='uno@test.cl', mensaje='Primer mensaje enviado para prueba.'
        )
        m2 = MensajeContacto.objects.create(
            nombre='Segundo', correo='dos@test.cl', asunto='Soporte', mensaje='Segundo mensaje enviado para prueba.'
        )
        self.client.force_authenticate(self.admin.user)
        res = self.client.get(self.url_admin)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual([item['id'] for item in res.data], [m2.id, m1.id])
        self.assertEqual(res.data[0]['nombre'], 'Segundo')
        self.assertEqual(res.data[0]['asunto'], 'Soporte')
        self.assertIn('fecha_creacion', res.data[0])
        self.assertIn('leido', res.data[0])
