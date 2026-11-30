import math
from datetime import datetime
from bson import ObjectId
from db import get_collection


def to_public_dto(doc: dict) -> dict:
    """
    Convierte un documento de MongoDB a la estructura DTO público (CC-06).
    Oculta stock físico y reservado; calcula 'disponible' e 'imagen' principal.
    """
    doc_id = doc.get('sku') or str(doc.get('_id'))
    stock = doc.get('stock') or {}
    fisico = stock.get('fisico', doc.get('stock_fisico', 0))
    reservado = stock.get('reservado', doc.get('stock_reservado', 0))
    disponible = max(0, int(fisico) - int(reservado))
    imagenes = doc.get('imagenes') or []
    imagen = imagenes[0] if (imagenes and len(imagenes) > 0) else ''

    return {
        'id': doc_id,
        'sku': doc.get('sku', doc_id),
        'nombre': doc.get('nombre', ''),
        'descripcion': doc.get('descripcion', ''),
        'categoria': doc.get('categoria', 'General'),
        'precio': int(doc.get('precio', 0)),
        'moneda': doc.get('moneda', 'CLP'),
        'imagenes': imagenes,
        'imagen': imagen,
        'disponible': disponible,
    }


def to_admin_dto(doc: dict) -> dict:
    """
    Convierte un documento de MongoDB a la estructura DTO de administración.
    Retorna tanto el objeto 'stock' anidado como los campos aplanados para compatibilidad total.
    """
    doc_id = doc.get('sku') or str(doc.get('_id'))
    stock = doc.get('stock') or {}
    fisico = int(stock.get('fisico', doc.get('stock_fisico', 0)))
    reservado = int(stock.get('reservado', doc.get('stock_reservado', 0)))
    disponible = max(0, fisico - reservado)

    creado_en = doc.get('creado_en') or datetime.utcnow()
    actualizado_en = doc.get('actualizado_en') or datetime.utcnow()

    return {
        'id': doc_id,
        '_id': str(doc.get('_id')),
        'sku': doc.get('sku', doc_id),
        'nombre': doc.get('nombre', ''),
        'descripcion': doc.get('descripcion', ''),
        'categoria': doc.get('categoria', 'General'),
        'precio': int(doc.get('precio', 0)),
        'moneda': doc.get('moneda', 'CLP'),
        'stock': {'fisico': fisico, 'reservado': reservado},
        'stock_fisico': fisico,
        'stock_reservado': reservado,
        'disponible': disponible,
        'imagenes': doc.get('imagenes') or [],
        'activo': bool(doc.get('activo', True)),
        'version': int(doc.get('version', 1)),
        'creado_en': creado_en,
        'actualizado_en': actualizado_en,
    }


def buscar_producto(id_or_sku: str):
    """
    Busca un documento por 'sku' o por '_id' (ObjectId).
    No altera el documento encontrado.
    """
    col = get_collection('productos')
    # 1. Búsqueda por SKU
    doc = col.find_one({'sku': id_or_sku})
    if doc:
        return doc

    # 2. Búsqueda por ObjectId si es un identificador hexadecimal válido de 24 caracteres
    if ObjectId.is_valid(id_or_sku):
        doc = col.find_one({'_id': ObjectId(id_or_sku)})
        if doc:
            return doc

    # 3. Búsqueda por string de _id si fuese guardado como string
    doc = col.find_one({'_id': id_or_sku})
    return doc


def listar_publico(page: int = 1, page_size: int = 8, categoria: str = None, search: str = None) -> dict:
    """
    Listado público paginado de productos activos (RF-20, RNF-03).
    """
    col = get_collection('productos')
    filtro = {'activo': True}

    if categoria:
        filtro['categoria'] = categoria
    if search:
        filtro['nombre'] = {'$regex': search, '$options': 'i'}

    page = max(1, int(page))
    page_size = min(50, max(1, int(page_size)))

    total = col.count_documents(filtro)
    total_pages = max(1, math.ceil(total / page_size))
    if page > total_pages and total > 0:
        page = total_pages

    cursor = col.find(filtro).skip((page - 1) * page_size).limit(page_size)
    items = [to_public_dto(d) for d in cursor]

    return {
        'items': items,
        'total': total,
        'page': page,
        'pageSize': page_size,
        'totalPages': total_pages,
    }


def obtener_publico(id_or_sku: str):
    """
    Retorna el detalle público de un producto si existe y está activo (RF-21).
    """
    doc = buscar_producto(id_or_sku)
    if not doc or not doc.get('activo', False):
        return None
    return to_public_dto(doc)


def listar_admin() -> list:
    """
    Retorna todos los productos para la consola de administración.
    """
    col = get_collection('productos')
    cursor = col.find().sort([('creado_en', -1), ('_id', -1)])
    return [to_admin_dto(d) for d in cursor]


def crear_producto(datos: dict) -> dict:
    """
    Crea un nuevo producto en MongoDB Atlas respetando el formato existente.
    """
    col = get_collection('productos')
    sku = (datos.get('sku') or '').strip()
    if not sku:
        # Generar SKU correlativo PROD-XXX
        total = col.count_documents({}) + 1
        sku = f"PROD-{total:03d}"

    now = datetime.utcnow()
    stock_fisico = int(datos.get('stock_fisico', 0))

    nuevo_doc = {
        'sku': sku,
        'nombre': datos['nombre'].strip(),
        'descripcion': datos['descripcion'].strip(),
        'categoria': datos.get('categoria', 'General'),
        'precio': int(datos['precio']),
        'moneda': datos.get('moneda', 'CLP'),
        'stock': {
            'fisico': stock_fisico,
            'reservado': 0,
        },
        'imagenes': datos.get('imagenes', []),
        'activo': bool(datos.get('activo', True)),
        'version': 1,
        'creado_en': now,
        'actualizado_en': now,
    }

    result = col.insert_one(nuevo_doc)
    nuevo_doc['_id'] = result.inserted_id
    return to_admin_dto(nuevo_doc)


def editar_producto(id_or_sku: str, datos: dict):
    """
    Edita los datos básicos de un producto (nombre, descripción, precio, imágenes, categoría).
    El ID/SKU es inmutable y no modifica el stock directamente (RF-19).
    """
    col = get_collection('productos')
    doc = buscar_producto(id_or_sku)
    if not doc:
        return None

    update_fields = {
        'nombre': datos['nombre'].strip(),
        'descripcion': datos['descripcion'].strip(),
        'precio': int(datos['precio']),
        'actualizado_en': datetime.utcnow(),
    }
    if 'imagenes' in datos and datos['imagenes'] is not None:
        update_fields['imagenes'] = datos['imagenes']
    if 'categoria' in datos and datos['categoria']:
        update_fields['categoria'] = datos['categoria']

    col.update_one(
        {'_id': doc['_id']},
        {
            '$set': update_fields,
            '$inc': {'version': 1},
        }
    )

    doc_actualizado = col.find_one({'_id': doc['_id']})
    return to_admin_dto(doc_actualizado)


def cambiar_estado(id_or_sku: str, activo: bool):
    """
    Activa o desactiva un producto sin alterar sus datos ni reservas (RF-18).
    """
    col = get_collection('productos')
    doc = buscar_producto(id_or_sku)
    if not doc:
        return None

    col.update_one(
        {'_id': doc['_id']},
        {
            '$set': {
                'activo': bool(activo),
                'actualizado_en': datetime.utcnow(),
            }
        }
    )

    doc_actualizado = col.find_one({'_id': doc['_id']})
    return to_admin_dto(doc_actualizado)


def ajustar_stock(id_or_sku: str, nuevo_valor: int, admin_email: str = 'admin@bananascript.cl'):
    """
    Ajusta el stock físico de un producto y registra el movimiento de auditoría (RF-19).
    Regla RB-05: El nuevo stock físico nunca puede ser inferior al stock reservado.
    """
    col_prod = get_collection('productos')
    col_mov = get_collection('movimientos_stock')

    doc = buscar_producto(id_or_sku)
    if not doc:
        return None, 'Producto no encontrado.'

    stock = doc.get('stock') or {}
    fisico_actual = int(stock.get('fisico', 0))
    reservado_actual = int(stock.get('reservado', 0))

    if nuevo_valor < reservado_actual:
        return None, f"No puede ser menor al stock reservado ({reservado_actual})."

    now = datetime.utcnow()

    # Actualizar producto
    col_prod.update_one(
        {'_id': doc['_id']},
        {
            '$set': {
                'stock.fisico': nuevo_valor,
                'actualizado_en': now,
            },
            '$inc': {'version': 1},
        }
    )

    # Registrar movimiento de stock
    movimiento = {
        'productoId': doc.get('sku') or str(doc['_id']),
        'productoNombre': doc.get('nombre', ''),
        'anterior': fisico_actual,
        'nuevo': nuevo_valor,
        'admin': admin_email,
        'fecha': now,
    }
    col_mov.insert_one(movimiento)

    doc_actualizado = col_prod.find_one({'_id': doc['_id']})
    return to_admin_dto(doc_actualizado), None


def listar_movimientos() -> list:
    """
    Retorna el historial de movimientos de auditoría de stock.
    """
    col = get_collection('movimientos_stock')
    cursor = col.find().sort('fecha', -1).limit(200)
    movimientos = []
    for m in cursor:
        m['id'] = str(m.pop('_id'))
        movimientos.append(m)
    return movimientos
