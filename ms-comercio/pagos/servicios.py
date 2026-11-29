import logging
from datetime import timedelta

import requests
from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone

from . import ordenes_adapter
from .models import CorreoPendiente, Pago

log = logging.getLogger(__name__)

MAX_INTENTOS_CORREO = 5


# ---------------------------------------------------------------- inventario
def consolidar_inventario(pago):
    """Llama a ms-catalogo para consumir la reserva y descontar stock fisico.

    El endpoint es idempotente: reintentar no descuenta dos veces.
    Devuelve True si quedo consolidado. Si ms-catalogo responde 409 (reserva
    vencida o sin stock) el pago se marca para revision manual y no se reintenta.
    """
    if pago.inventario_consolidado:
        return True
    if pago.requiere_revision:
        return False
    orden = ordenes_adapter.obtener_orden(pago.orden_id)
    if not orden:
        return False
    try:
        r = requests.post(
            f'{settings.CATALOGO_URL}/api/v1/inventario/consolidar/',
            json={'orden_id': pago.orden_id, 'items': orden['items']},
            headers={'X-Service-Token': settings.SERVICE_TOKEN},
            timeout=10,
        )
    except requests.RequestException as exc:
        log.warning('consolidar %s fallo: %s', pago.orden_id, exc)
        return False
    if r.status_code in (200, 201):
        pago.inventario_consolidado = True
        pago.save(update_fields=['inventario_consolidado', 'actualizado_en'])
        return True
    if r.status_code == 409:
        pago.requiere_revision = True
        pago.motivo_revision = r.text[:255]
        pago.save(update_fields=['requiere_revision', 'motivo_revision', 'actualizado_en'])
        log.error('REVISION MANUAL: pago %s cobrado pero consolidar dio 409: %s',
                  pago.orden_id, r.text[:200])
        return False
    log.warning('consolidar %s respondio %s: %s', pago.orden_id, r.status_code, r.text[:200])
    return False


# -------------------------------------------------------------------- correo
def _cuerpo_comprobante(orden, pago):
    lineas = [f'Orden #{orden["id"]} confirmada', '']
    for it in orden['items']:
        lineas.append(f'- {it["nombre"]} x{it["cantidad"]}: ${it["precio"] * it["cantidad"]:,} CLP')
    lineas += ['', f'Total pagado: ${pago.monto:,} CLP']
    codigo = (pago.detalle or {}).get('authorization_code')
    if codigo:
        lineas.append(f'Codigo de autorizacion: {codigo}')
    return '\n'.join(lineas)


def encolar_correos_orden(orden, pago):
    """Crea un correo para el cliente y otro para el administrador (una sola vez por orden)."""
    asunto = f'Orden #{orden["id"]} confirmada'
    cuerpo = _cuerpo_comprobante(orden, pago)
    destinatarios = {d for d in (orden['cliente_email'], settings.ADMIN_EMAIL) if d}
    for destinatario in destinatarios:
        CorreoPendiente.objects.get_or_create(
            orden_id=str(orden['id']), destinatario=destinatario,
            defaults={'asunto': asunto, 'cuerpo': cuerpo})


def procesar_correos():
    """Intenta enviar los correos pendientes. Espera creciente: 2, 4, 8, 16 minutos."""
    ahora = timezone.now()
    pendientes = CorreoPendiente.objects.filter(
        enviado=False, intentos__lt=MAX_INTENTOS_CORREO, proximo_intento__lte=ahora)
    enviados = 0
    for c in pendientes:
        try:
            send_mail(c.asunto, c.cuerpo, settings.DEFAULT_FROM_EMAIL, [c.destinatario])
            c.enviado = True
            enviados += 1
        except Exception as exc:  # noqa: BLE001 - cualquier fallo SMTP debe reintentarse
            c.intentos += 1
            c.ultimo_error = str(exc)[:500]
            c.proximo_intento = timezone.now() + timedelta(minutes=2 ** c.intentos)
            log.warning('correo %s fallo (intento %s): %s', c.pk, c.intentos, exc)
        c.save()
    return enviados


# ----------------------------------------------------------------- post pago
def completar_postpago(pago):
    """Consolida stock y envia correos. Se puede llamar varias veces sin efectos duplicados."""
    orden = ordenes_adapter.obtener_orden(pago.orden_id)
    consolidar_inventario(pago)
    if orden:
        encolar_correos_orden(orden, pago)
    procesar_correos()


def reintentar_pendientes():
    """Para el comando de cron: reintenta consolidaciones y correos que fallaron."""
    for pago in Pago.objects.filter(
            estado=Pago.Estado.CONFIRMADO, inventario_consolidado=False, requiere_revision=False):
        consolidar_inventario(pago)
    return procesar_correos()