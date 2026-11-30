import os
import requests
from django.db import transaction
from rest_framework.exceptions import ValidationError

from .models import CarritoUsuario, ItemCarritoUsuario

MS_CATALOGO_URL = os.getenv('MS_CATALOGO_URL', 'http://localhost:8001/api/v1').rstrip('/')
CATALOGO_TIMEOUT = float(os.getenv('MS_CATALOGO_TIMEOUT', '5.0'))


def _parsear_cantidad_estricta(raw_cantidad) -> int:
    """Exige entero positivo (>= 1). Rechaza 0, negativos, decimales o booleanos."""
    if isinstance(raw_cantidad, bool):
        raise ValidationError({'cantidad': 'La cantidad debe ser un número entero positivo.'})
    if isinstance(raw_cantidad, int):
        valor = raw_cantidad
    elif isinstance(raw_cantidad, float):
        if not raw_cantidad.is_integer():
            raise ValidationError({'cantidad': 'No se permiten cantidades decimales.'})
        valor = int(raw_cantidad)
    elif isinstance(raw_cantidad, str):
        texto = raw_cantidad.strip()
        if not texto.isdigit():
            raise ValidationError({'cantidad': 'La cantidad debe ser un entero positivo.'})
        valor = int(texto)
    else:
        raise ValidationError({'cantidad': 'La cantidad debe ser un entero positivo.'})

    if valor <= 0:
        raise ValidationError({'cantidad': 'La cantidad debe ser mayor o igual a 1.'})
    return valor


def obtener_producto_catalogo(producto_id: str) -> dict | None:
    """Consulta el detalle público de un producto en ms-catalogo."""
    url = f"{MS_CATALOGO_URL}/productos/{producto_id}/"
    try:
        resp = requests.get(url, timeout=CATALOGO_TIMEOUT)
    except requests.RequestException as exc:
        raise ValidationError({
            'catalogo': f'No fue posible consultar el producto "{producto_id}" en ms-catalogo: {exc}'
        })

    if resp.status_code == 404:
        return None
    if resp.status_code >= 400:
        raise ValidationError({
            'catalogo': f'Error al consultar producto "{producto_id}" en ms-catalogo (HTTP {resp.status_code}).'
        })

    payload = resp.json()
    if isinstance(payload, dict) and isinstance(payload.get('data'), dict):
        return payload['data']
    return payload if isinstance(payload, dict) else None


def normalizar_items_entrada(items_raw) -> list[dict]:
    """Valida formato de ítems y consolida líneas repetidas por producto_id."""
    if items_raw is None:
        return []
    if not isinstance(items_raw, list):
        raise ValidationError({'items': 'El campo items debe ser una lista.'})

    acumulado: dict[str, int] = {}
    for idx, entry in enumerate(items_raw):
        if not isinstance(entry, dict):
            raise ValidationError({'items': f'El elemento en posición {idx} no es válido.'})

        prod_id = str(
            entry.get('producto_id')
            or entry.get('id')
            or entry.get('productoId')
            or ''
        ).strip()
        if not prod_id:
            raise ValidationError({'producto_id': f'Falta el identificador de producto en la línea {idx}.'})

        raw_cant = entry.get('cantidad')
        cant = _parsear_cantidad_estricta(raw_cant)
        acumulado[prod_id] = acumulado.get(prod_id, 0) + cant

    return [{'producto_id': pid, 'cantidad': cant} for pid, cant in acumulado.items()]


def calcular_carrito_desde_items(items_raw) -> dict:
    """Calcula subtotales y total en CLP sin confiar en precios enviados por el cliente."""
    items_limpios = normalizar_items_entrada(items_raw)

    lineas = []
    ajustes = []
    total_clp = 0
    tiene_incidencias = False

    for item in items_limpios:
        pid = item['producto_id']
        solicitada = item['cantidad']
        prod = obtener_producto_catalogo(pid)

        if not prod:
            tiene_incidencias = True
            incidencia = {
                'producto_id': pid,
                'motivo': 'NO_DISPONIBLE',
                'mensaje': 'El producto no existe o no está activo en el catálogo.',
                'cantidad_solicitada': solicitada,
                'cantidad_aplicada': 0,
            }
            ajustes.append(incidencia)
            lineas.append({
                'producto_id': pid,
                'nombre': f'Producto {pid}',
                'precio_unitario_clp': 0,
                'cantidad_solicitada': solicitada,
                'cantidad_valida': 0,
                'subtotal_clp': 0,
                'moneda': 'CLP',
                'disponible': 0,
                'estado': 'NO_DISPONIBLE',
                'mensaje': incidencia['mensaje'],
            })
            continue

        nombre = str(prod.get('nombre') or pid)
        disponible = int(prod.get('disponible') or 0)
        precio_clp = int(prod.get('precio') or 0)
        moneda = str(prod.get('moneda') or 'CLP')

        if precio_clp <= 0:
            tiene_incidencias = True
            incidencia = {
                'producto_id': pid,
                'motivo': 'PRECIO_INVALIDO',
                'mensaje': f'"{nombre}" no tiene un precio CLP válido.',
                'cantidad_solicitada': solicitada,
                'cantidad_aplicada': 0,
            }
            ajustes.append(incidencia)
            lineas.append({
                'producto_id': pid,
                'nombre': nombre,
                'precio_unitario_clp': 0,
                'cantidad_solicitada': solicitada,
                'cantidad_valida': 0,
                'subtotal_clp': 0,
                'moneda': moneda,
                'disponible': disponible,
                'estado': 'NO_DISPONIBLE',
                'mensaje': incidencia['mensaje'],
            })
            continue

        if disponible <= 0:
            tiene_incidencias = True
            incidencia = {
                'producto_id': pid,
                'motivo': 'AGOTADO',
                'mensaje': f'"{nombre}" está agotado (0 unidades disponibles).',
                'cantidad_solicitada': solicitada,
                'cantidad_aplicada': 0,
            }
            ajustes.append(incidencia)
            lineas.append({
                'producto_id': pid,
                'nombre': nombre,
                'precio_unitario_clp': precio_clp,
                'cantidad_solicitada': solicitada,
                'cantidad_valida': 0,
                'subtotal_clp': 0,
                'moneda': moneda,
                'disponible': 0,
                'estado': 'AGOTADO',
                'mensaje': incidencia['mensaje'],
            })
            continue

        if solicitada > disponible:
            tiene_incidencias = True
            subtotal = precio_clp * disponible
            total_clp += subtotal
            incidencia = {
                'producto_id': pid,
                'motivo': 'STOCK_INSUFICIENTE',
                'mensaje': (
                    f'Para "{nombre}" solicitaste {solicitada}, pero solo hay {disponible} '
                    f'disponibles. Se calculó con {disponible}.'
                ),
                'cantidad_solicitada': solicitada,
                'cantidad_aplicada': disponible,
            }
            ajustes.append(incidencia)
            lineas.append({
                'producto_id': pid,
                'nombre': nombre,
                'precio_unitario_clp': precio_clp,
                'cantidad_solicitada': solicitada,
                'cantidad_valida': disponible,
                'subtotal_clp': subtotal,
                'moneda': moneda,
                'disponible': disponible,
                'estado': 'AJUSTADO_STOCK',
                'mensaje': incidencia['mensaje'],
            })
            continue

        subtotal = precio_clp * solicitada
        total_clp += subtotal
        lineas.append({
            'producto_id': pid,
            'nombre': nombre,
            'precio_unitario_clp': precio_clp,
            'cantidad_solicitada': solicitada,
            'cantidad_valida': solicitada,
            'subtotal_clp': subtotal,
            'moneda': moneda,
            'disponible': disponible,
            'estado': 'OK',
            'mensaje': None,
        })

    return {
        'moneda': 'CLP',
        'items': lineas,
        'total_clp': total_clp,
        'ajustes': ajustes,
        'valido_para_checkout': (len(lineas) > 0 and not tiene_incidencias),
    }


@transaction.atomic
def fusionar_carrito_usuario(usuario_id: str, items_anonimos_raw) -> dict:
    """Combina carrito anónimo con el carrito guardado del usuario sumando cantidades."""
    anonimos = normalizar_items_entrada(items_anonimos_raw)

    carrito, _ = CarritoUsuario.objects.get_or_create(usuario_id=str(usuario_id))
    guardados = {
        item.producto_id: item.cantidad
        for item in carrito.items.select_for_update()
    }

    combinado: dict[str, int] = dict(guardados)
    for entry in anonimos:
        pid = entry['producto_id']
        combinado[pid] = combinado.get(pid, 0) + entry['cantidad']

    calculo = calcular_carrito_desde_items([
        {'producto_id': pid, 'cantidad': cant}
        for pid, cant in combinado.items()
    ])

    # Persistir solo líneas con cantidad válida > 0 (y registrar ajustes si hubo cambios/agotados)
    carrito.items.all().delete()
    items_persistidos = []
    for linea in calculo['items']:
        if linea['cantidad_valida'] > 0:
            ItemCarritoUsuario.objects.create(
                carrito=carrito,
                producto_id=linea['producto_id'],
                cantidad=linea['cantidad_valida'],
            )
            items_persistidos.append({
                'producto_id': linea['producto_id'],
                'cantidad': linea['cantidad_valida'],
                'nombre': linea['nombre'],
                'precio_unitario_clp': linea['precio_unitario_clp'],
                'subtotal_clp': linea['subtotal_clp'],
                'moneda': linea['moneda'],
                'estado': linea['estado'],
                'mensaje': linea['mensaje'],
            })

    return {
        'moneda': 'CLP',
        'items': items_persistidos,
        'lineas_detalle': calculo['items'],
        'total_clp': calculo['total_clp'],
        'ajustes': calculo['ajustes'],
        'hubo_ajustes': len(calculo['ajustes']) > 0,
        'valido_para_checkout': calculo['valido_para_checkout'],
    }