from django.conf import settings
from django.core.mail import send_mail


def construir_enlace_activacion(token):
    base = getattr(settings, 'FRONTEND_URL', 'http://localhost:5173').rstrip('/')
    return f"{base}/activar-cuenta?token={token}"


def enviar_correo_activacion(usuario, token):
    enlace = construir_enlace_activacion(token)
    horas = getattr(settings, 'ACTIVATION_TOKEN_HOURS', 24)
    asunto = 'Activa tu cuenta en BananaScript'
    mensaje = (
        f"Hola {usuario.nombre},\n\n"
        f"Se ha creado una cuenta para ti en BananaScript.\n"
        f"Para activarla y definir tu contraseña, ingresa al siguiente enlace:\n\n"
        f"{enlace}\n\n"
        f"Este enlace es de un solo uso y expira en {horas} horas.\n"
        f"Si no esperabas este correo, puedes ignorarlo."
    )
    send_mail(asunto, mensaje, settings.DEFAULT_FROM_EMAIL, [usuario.email], fail_silently=False)
    return enlace

