import csv
import io
import logging

from django.contrib.auth import get_user_model
from django.db import transaction
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from usuarios.models import MensajeContacto, Usuario
from usuarios.permissions import EsAdmin, obtener_perfil
from usuarios.serializers import (
    ActivacionSerializer,
    MensajeContactoCrearSerializer,
    MensajeContactoSerializer,
    RegistroClienteSerializer,
    UsuarioCrearSerializer,
    UsuarioEditarSerializer,
    UsuarioSerializer,
)
from usuarios.services import construir_enlace_activacion, enviar_correo_activacion

logger = logging.getLogger(__name__)
User = get_user_model()

NO_ENCONTRADO = {'error': 'Hubo un error: registro no encontrado'}
ULTIMO_ADMIN = {'error': 'Operación no permitida: es el último administrador activo del sistema.'}


def _obtener_usuario(usuario_id):
    return Usuario.objects.select_related('user').filter(pk=usuario_id).first()


def _es_el_mismo(request, usuario):
    perfil = obtener_perfil(request.user)
    return perfil is not None and perfil.pk == usuario.pk


def _crear_usuario_pendiente(serializer, rol=None):
    """Crea User inactivo + Usuario Pendiente, genera token de 24h y envía correo."""
    try:
        with transaction.atomic():
            data = serializer.validated_data
            email = data['email']
            user = User(
                username=email,
                email=email,
                is_active=False,
                first_name=data['nombre'],
                last_name=data['apellido'],
            )
            user.set_unusable_password()
            user.save()

            save_kwargs = {'user': user, 'state': Usuario.STATE_PENDIENTE}
            if rol is not None:
                save_kwargs['rol'] = rol
            usuario = serializer.save(**save_kwargs)
            token = usuario.generar_token_activacion()
            enviar_correo_activacion(usuario, token)
    except Exception:
        logger.exception('Error al crear usuario / enviar correo de activación')
        return Response(
            {'error': 'No se pudo enviar el correo de activación. El usuario no fue creado.'},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    return Response(
        {'mensaje': 'Usuario creado. Se envió un enlace de activación válido por 24 horas.',
         'data': UsuarioSerializer(usuario).data},
        status=status.HTTP_201_CREATED,
    )


# 0. AUTO-REGISTRO PÚBLICO (siempre rol CLIENTE)
@extend_schema(request=RegistroClienteSerializer, responses={201: UsuarioSerializer})
@api_view(['POST'])
@permission_classes([AllowAny])
def auth_registro(request):
    serializer = RegistroClienteSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    return _crear_usuario_pendiente(serializer, rol=Usuario.ROL_CLIENTE)


# 0b. PERFIL DEL USUARIO AUTENTICADO (/auth/me/)
@extend_schema(responses={200: UsuarioSerializer})
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def auth_me(request):
    perfil = obtener_perfil(request.user)
    if perfil is not None:
        if perfil.state == Usuario.STATE_BLOQUEADO:
            return Response({'error': 'Tu cuenta está bloqueada.'}, status=status.HTTP_403_FORBIDDEN)
        return Response(UsuarioSerializer(perfil).data, status=status.HTTP_200_OK)
    if request.user.is_superuser:
        return Response({
            'id': 0,
            'nombre': request.user.first_name or request.user.username,
            'apellido': request.user.last_name or '',
            'email': request.user.email or request.user.username,
            'rol': Usuario.ROL_ADMIN,
            'state': Usuario.STATE_ACTIVO,
        }, status=status.HTTP_200_OK)
    return Response({'error': 'Perfil de usuario no encontrado.'}, status=status.HTTP_404_NOT_FOUND)


# 1. LISTAR Y CREAR (RF-11)
@extend_schema(methods=['GET'], responses={200: UsuarioSerializer(many=True)})
@extend_schema(methods=['POST'], request=UsuarioCrearSerializer, responses={201: UsuarioSerializer})
@api_view(['GET', 'POST'])
@permission_classes([EsAdmin])
def main_usuarios(request):
    if request.method == 'GET':
        usuarios = Usuario.objects.all().order_by('nombre')
        state = request.query_params.get('state')
        if state:
            usuarios = usuarios.filter(state=state)
        serializer = UsuarioSerializer(usuarios, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    serializer = UsuarioCrearSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    return _crear_usuario_pendiente(serializer)


# 2. ACTIVAR CUENTA CON EL ENLACE (RF-11) - público
@extend_schema(request=ActivacionSerializer, responses={200: OpenApiTypes.OBJECT})
@api_view(['POST'])
@permission_classes([AllowAny])
def usuario_activar(request):
    serializer = ActivacionSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    token_hash = Usuario.hash_token(serializer.validated_data['token'])
    usuario = Usuario.objects.select_related('user').filter(
        activation_token_hash=token_hash, state=Usuario.STATE_PENDIENTE
    ).first()

    if usuario is None:
        return Response({'error': 'Enlace de activación inválido o ya utilizado.'},
                        status=status.HTTP_400_BAD_REQUEST)
    if not usuario.token_vigente():
        return Response({'error': 'El enlace de activación expiró. Solicita uno nuevo al administrador.'},
                        status=status.HTTP_410_GONE)

    with transaction.atomic():
        user = usuario.user
        if user is None:
            user = User(username=usuario.email, email=usuario.email)
        user.set_password(serializer.validated_data['password'])
        user.is_active = True
        user.save()

        usuario.user = user
        usuario.state = Usuario.STATE_ACTIVO
        usuario.activation_token_hash = None   # token de un solo uso
        usuario.activation_expires = None
        usuario.save()

    return Response({'mensaje': 'Cuenta activada correctamente. Ya puedes iniciar sesión.'},
                    status=status.HTTP_200_OK)


# 3. REENVIAR ENLACE DE ACTIVACIÓN (genera uno nuevo e invalida el anterior)
@extend_schema(request=None, responses={200: OpenApiTypes.OBJECT})
@api_view(['POST'])
@permission_classes([EsAdmin])
def usuario_reenviar_activacion(request, usuario_id):
    usuario = _obtener_usuario(usuario_id)
    if usuario is None:
        return Response(NO_ENCONTRADO, status=status.HTTP_404_NOT_FOUND)
    if usuario.state != Usuario.STATE_PENDIENTE:
        return Response({'error': 'Solo se puede reenviar la activación a usuarios pendientes.'},
                        status=status.HTTP_400_BAD_REQUEST)
    try:
        token = usuario.generar_token_activacion()
        enviar_correo_activacion(usuario, token)
    except Exception:
        logger.exception('Error al reenviar correo de activación')
        return Response({'error': 'No se pudo enviar el correo de activación.'},
                        status=status.HTTP_503_SERVICE_UNAVAILABLE)
    return Response({'mensaje': 'Se envió un nuevo enlace de activación válido por 24 horas.'},
                    status=status.HTTP_200_OK)


# 4. VER DETALLE
@extend_schema(responses={200: UsuarioSerializer})
@api_view(['GET'])
@permission_classes([EsAdmin])
def usuario_ver(request, usuario_id):
    usuario = _obtener_usuario(usuario_id)
    if usuario is None:
        return Response(NO_ENCONTRADO, status=status.HTTP_404_NOT_FOUND)
    return Response(UsuarioSerializer(usuario).data, status=status.HTTP_200_OK)


# 5. EDITAR OTROS USUARIOS (RF-13, protege último admin RF-15)
@extend_schema(methods=['GET'], responses={200: UsuarioSerializer})
@extend_schema(methods=['PUT', 'PATCH'], request=UsuarioEditarSerializer, responses={200: UsuarioSerializer})
@api_view(['GET', 'PUT', 'PATCH'])
@permission_classes([EsAdmin])
def usuario_actualiza(request, usuario_id):
    usuario = _obtener_usuario(usuario_id)
    if usuario is None:
        return Response(NO_ENCONTRADO, status=status.HTTP_404_NOT_FOUND)

    if request.method == 'GET':
        return Response(UsuarioSerializer(usuario).data, status=status.HTTP_200_OK)

    serializer = UsuarioEditarSerializer(usuario, data=request.data, partial=(request.method == 'PATCH'))
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    with transaction.atomic():
        # Bloqueo de fila para evitar condiciones de carrera al quitar el rol al último admin
        list(Usuario.admins_activos().select_for_update())
        usuario.refresh_from_db()
        if ('rol' in serializer.validated_data
                and serializer.validated_data['rol'] != Usuario.ROL_ADMIN
                and usuario.es_ultimo_admin()):
            return Response(ULTIMO_ADMIN, status=status.HTTP_409_CONFLICT)

        usuario = serializer.save()
        if usuario.user:
            usuario.user.username = usuario.email
            usuario.user.email = usuario.email
            usuario.user.first_name = usuario.nombre
            usuario.user.last_name = usuario.apellido
            usuario.user.save(update_fields=['username', 'email', 'first_name', 'last_name'])

    return Response({'mensaje': 'Usuario actualizado', 'data': UsuarioSerializer(usuario).data},
                    status=status.HTTP_200_OK)


# 6. BLOQUEAR (RF-14, protege último admin RF-15)
@extend_schema(request=None, responses={200: OpenApiTypes.OBJECT})
@api_view(['POST', 'PATCH'])
@permission_classes([EsAdmin])
def usuario_bloquea(request, usuario_id):
    usuario = _obtener_usuario(usuario_id)
    if usuario is None:
        return Response(NO_ENCONTRADO, status=status.HTTP_404_NOT_FOUND)
    if _es_el_mismo(request, usuario):
        return Response({'error': 'No puedes bloquear tu propia cuenta.'}, status=status.HTTP_400_BAD_REQUEST)
    if usuario.state == Usuario.STATE_BLOQUEADO:
        return Response({'error': 'El usuario ya está bloqueado.'}, status=status.HTTP_400_BAD_REQUEST)

    with transaction.atomic():
        list(Usuario.admins_activos().select_for_update())
        usuario.refresh_from_db()
        if usuario.es_ultimo_admin():
            return Response(ULTIMO_ADMIN, status=status.HTTP_409_CONFLICT)

        usuario.state = Usuario.STATE_BLOQUEADO
        usuario.save(update_fields=['state', 'updated'])
        if usuario.user:
            # is_active=False hace que simplejwt rechace sus tokens y no pueda iniciar sesión
            usuario.user.is_active = False
            usuario.user.save(update_fields=['is_active'])

    return Response({'mensaje': 'Usuario bloqueado correctamente'}, status=status.HTTP_200_OK)


# 7. DESBLOQUEAR (RF-14)
@extend_schema(request=None, responses={200: OpenApiTypes.OBJECT})
@api_view(['POST', 'PATCH'])
@permission_classes([EsAdmin])
def usuario_desbloquea(request, usuario_id):
    usuario = _obtener_usuario(usuario_id)
    if usuario is None:
        return Response(NO_ENCONTRADO, status=status.HTTP_404_NOT_FOUND)
    if usuario.state != Usuario.STATE_BLOQUEADO:
        return Response({'error': 'El usuario no está bloqueado.'}, status=status.HTTP_400_BAD_REQUEST)

    with transaction.atomic():
        activado = bool(usuario.user and usuario.user.has_usable_password())
        usuario.state = Usuario.STATE_ACTIVO if activado else Usuario.STATE_PENDIENTE
        usuario.save(update_fields=['state', 'updated'])
        if usuario.user and activado:
            usuario.user.is_active = True
            usuario.user.save(update_fields=['is_active'])

    return Response({'mensaje': 'Usuario desbloqueado correctamente', 'state': usuario.state},
                    status=status.HTTP_200_OK)


# 8. ELIMINAR (protege último admin RF-15)
@extend_schema(request=None, responses={200: OpenApiTypes.OBJECT})
@api_view(['DELETE'])
@permission_classes([EsAdmin])
def usuario_elimina(request, usuario_id):
    usuario = _obtener_usuario(usuario_id)
    if usuario is None:
        return Response(NO_ENCONTRADO, status=status.HTTP_404_NOT_FOUND)
    if _es_el_mismo(request, usuario):
        return Response({'error': 'No puedes eliminar tu propia cuenta.'}, status=status.HTTP_400_BAD_REQUEST)

    with transaction.atomic():
        list(Usuario.admins_activos().select_for_update())
        usuario.refresh_from_db()
        if usuario.es_ultimo_admin():
            return Response(ULTIMO_ADMIN, status=status.HTTP_409_CONFLICT)
        user = usuario.user
        usuario.delete()
        if user:
            user.delete()

    return Response({'mensaje': 'Usuario eliminado definitivamente'}, status=status.HTTP_200_OK)



# 10. CONTACTO (HU-07 / RF-05, RF-06)
@extend_schema(request=MensajeContactoCrearSerializer, responses={201: OpenApiTypes.OBJECT})
@api_view(['POST'])
@permission_classes([AllowAny])
def contacto_enviar(request):
    serializer = MensajeContactoCrearSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    serializer.save()
    return Response({'mensaje': 'Mensaje enviado correctamente.'}, status=status.HTTP_201_CREATED)


@extend_schema(responses={200: MensajeContactoSerializer(many=True)})
@api_view(['GET'])
@permission_classes([EsAdmin])
def admin_contacto_lista(request):
    mensajes = MensajeContacto.objects.all().order_by('-fecha_creacion', '-id')
    return Response(MensajeContactoSerializer(mensajes, many=True).data, status=status.HTTP_200_OK)



# 11. IMPORTACIÓN MASIVA DE USUARIOS DESDE CSV (HU-05 / RF-12)
IMPORTAR_MAX_FILAS = 200
IMPORTAR_MAX_BYTES = 1024 * 1024  # 1 MB
IMPORTAR_COLUMNAS_REQUERIDAS = ('nombre', 'apellido', 'email')


def _leer_filas_csv(archivo):
    """
    Lee y valida el CSV. Devuelve (filas, error), donde filas es una lista de
    (numero_de_linea_en_el_csv, dict_normalizado) y error es un mensaje o None.
    """
    if archivo.size == 0:
        return None, 'El archivo CSV está vacío.'
    if archivo.size > IMPORTAR_MAX_BYTES:
        return None, 'El archivo CSV no puede superar 1 MB.'

    try:
        texto = archivo.read().decode('utf-8-sig')
    except UnicodeDecodeError:
        return None, 'El archivo debe estar codificado en UTF-8.'

    if not texto.strip():
        return None, 'El archivo CSV está vacío.'

    # Excel en configuración regional de Chile exporta con ';'
    cabecera = texto.splitlines()[0]
    delimitador = ';' if cabecera.count(';') > cabecera.count(',') else ','

    lector = csv.DictReader(io.StringIO(texto), delimiter=delimitador)
    lector.fieldnames = [(h or '').strip().lower() for h in (lector.fieldnames or [])]

    faltantes = [c for c in IMPORTAR_COLUMNAS_REQUERIDAS if c not in lector.fieldnames]
    if faltantes:
        return None, f"Faltan columnas requeridas en el CSV: {', '.join(faltantes)}."

    filas = []
    for registro in lector:
        valores = {k: (v or '').strip() for k, v in registro.items() if k}
        if not any(valores.values()):
            continue
        filas.append((lector.line_num, valores))

    if not filas:
        return None, 'El archivo CSV no contiene filas de datos.'
    if len(filas) > IMPORTAR_MAX_FILAS:
        return None, f'El archivo supera el límite de {IMPORTAR_MAX_FILAS} filas de datos.'
    return filas, None


def _importar_fila(numero, valores):
    """
    Crea un usuario Pendiente a partir de una fila. A diferencia del alta individual,
    si el correo falla el usuario se conserva y se informa una advertencia: no se
    detiene el lote. Nunca se manejan contraseñas.
    """
    email = valores.get('email', '').lower()
    resultado = {'fila': numero, 'email': email}

    serializer = UsuarioCrearSerializer(data={
        'nombre': valores.get('nombre', ''),
        'apellido': valores.get('apellido', ''),
        'email': email,
        'rol': (valores.get('rol') or '').upper() or Usuario.ROL_CLIENTE,
    })
    if not serializer.is_valid():
        resultado['estado'] = 'error'
        resultado['errores'] = {campo: [str(e) for e in errs] for campo, errs in serializer.errors.items()}
        return resultado

    # Cuenta de autenticación huérfana (sin perfil) con el mismo email
    if (User.objects.filter(username__iexact=email).exists()
            or User.objects.filter(email__iexact=email).exists()):
        resultado['estado'] = 'error'
        resultado['errores'] = {'email': ['Ya existe una cuenta con este email.']}
        return resultado

    data = serializer.validated_data
    try:
        with transaction.atomic():
            user = User(
                username=email,
                email=email,
                is_active=False,
                first_name=data['nombre'],
                last_name=data['apellido'],
            )
            user.set_unusable_password()
            user.save()
            usuario = serializer.save(user=user, state=Usuario.STATE_PENDIENTE)
            token = usuario.generar_token_activacion()
    except Exception:
        logger.exception('Error al importar usuario desde CSV (fila %s)', numero)
        resultado['estado'] = 'error'
        resultado['detalle'] = 'No se pudo crear el usuario.'
        return resultado

    resultado['estado'] = 'creado'
    resultado['enlace_activacion'] = construir_enlace_activacion(token)
    resultado['advertencia'] = None
    try:
        enviar_correo_activacion(usuario, token)
    except Exception:
        logger.exception('No se pudo enviar el correo de activación (fila %s)', numero)
        resultado['advertencia'] = ('No se pudo enviar el correo de activación. '
                                    'Comparte el enlace de activación manualmente.')
    return resultado


@extend_schema(
    request={
        'multipart/form-data': {
            'type': 'object',
            'properties': {'archivo': {'type': 'string', 'format': 'binary'}},
            'required': ['archivo'],
        }
    },
    responses={200: OpenApiTypes.OBJECT, 201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
)
@api_view(['POST'])
@permission_classes([EsAdmin])
def admin_usuarios_importar_csv(request):
    archivo = request.FILES.get('archivo') or request.FILES.get('file')
    if archivo is None:
        return Response({'error': "Debes adjuntar un archivo CSV en el campo 'archivo'."},
                        status=status.HTTP_400_BAD_REQUEST)

    filas, error = _leer_filas_csv(archivo)
    if error:
        return Response({'error': error}, status=status.HTTP_400_BAD_REQUEST)

    resultados = [_importar_fila(numero, valores) for numero, valores in filas]
    creados = sum(1 for r in resultados if r['estado'] == 'creado')
    cuerpo = {
        'total_filas': len(resultados),
        'creados': creados,
        'errores': len(resultados) - creados,
        'resultados': resultados,
    }
    codigo = status.HTTP_201_CREATED if creados else status.HTTP_200_OK
    return Response(cuerpo, status=codigo)
