import json
import re
import uuid
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.conf import settings
from django.db import IntegrityError, connection, transaction
from django.http import FileResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt

from .common import error, json_payload, rows_as_dicts


ALLOWED_CATEGORIES = {
    "impermeables": "Impermeables",
    "acolchonadas": "Acolchonadas",
    "deportivas": "Deportivas",
    "cuero": "Cuero",
    "chaqueta de cuero": "Cuero",
    "demin": "Demin",
    "de demin": "Demin",
    "de denim": "Demin",
    "denim": "Demin",
}
IMAGE_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
}
IMAGE_NAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,254}")


def _category(row):
    return {
        "id": row["id_categoria"],
        "tipoCategoria": row["tipo_categoria"],
        "descripcion": row["descripcion"],
        "activo": bool(row["activo"]),
    }


def _product(row):
    return {
        "id": row["id_producto"],
        "nombre": row["nombre"],
        "descripcion": row["descripcion"],
        "descripcionCorta": row["descripcion_corta"],
        "precio": row["precio"],
        "stockTotal": row["stock_total"],
        "imagen": row["imagen"],
        "categoria": {
            "id": row["id_categoria"],
            "tipoCategoria": row["tipo_categoria"],
            "descripcion": row["categoria_descripcion"],
            "activo": bool(row["categoria_activo"]),
        },
        "tallas": row["tallas"],
        "activo": bool(row["activo"]),
    }


PRODUCT_SELECT = """
    SELECT p.id_producto, p.nombre, p.descripcion, p.descripcion_corta,
           p.precio, p.stock_total, p.imagen, p.tallas, p.activo,
           c.id_categoria, c.tipo_categoria, c.descripcion AS categoria_descripcion,
           c.activo AS categoria_activo
    FROM productos p
    JOIN categorias c ON c.id_categoria = p.categoria_id
"""


def _product_by_id(product_id):
    with connection.cursor() as cursor:
        cursor.execute(PRODUCT_SELECT + " WHERE p.id_producto = %s", [product_id])
        rows = rows_as_dicts(cursor)
    return _product(rows[0]) if rows else None


def _products(where="", params=None, order_by="p.id_producto"):
    with connection.cursor() as cursor:
        cursor.execute(
            PRODUCT_SELECT + (f" WHERE {where}" if where else "") + f" ORDER BY {order_by}",
            params or [],
        )
        return [_product(row) for row in rows_as_dicts(cursor)]


def _normalize_category(value):
    normalized = " ".join(str(value or "").strip().lower().split())
    if normalized not in ALLOWED_CATEGORIES:
        raise ValueError(
            "La categoría no es válida. Solo se admiten: Impermeables, Acolchonadas, Deportivas, Cuero y Demin."
        )
    return ALLOWED_CATEGORIES[normalized]


def _get_sizes(value, stock_total=0):
    try:
        sizes = json.loads(value) if isinstance(value, str) else value
    except json.JSONDecodeError:
        sizes = None

    if isinstance(sizes, list):
        result = []
        seen = set()
        for item in sizes:
            if isinstance(item, str):
                name, quantity = item.strip(), 0
            elif isinstance(item, dict):
                name = str(item.get("talla") or item.get("nombre") or "").strip()
                try:
                    quantity = int(item.get("cantidad", 0))
                except (TypeError, ValueError):
                    raise ValueError("La cantidad de cada talla debe ser un número entero.")
            else:
                raise ValueError("El formato de tallas no es válido.")

            key = name.casefold()
            if not name or quantity < 0:
                raise ValueError("Cada talla debe tener un nombre y una cantidad no negativa.")
            if key in seen:
                raise ValueError("No se permiten tallas duplicadas en el producto.")
            seen.add(key)
            result.append({"talla": name, "cantidad": quantity})
        return result

    names = [name.strip() for name in str(value or "").split(",") if name.strip()]
    if not names:
        return []
    stock = max(0, int(stock_total or 0))
    base, remainder = divmod(stock, len(names))
    return [
        {"talla": name, "cantidad": base + (index < remainder)}
        for index, name in enumerate(names)
    ]


def _product_payload(payload, current=None):
    current = current or {}
    name = str(payload.get("nombre", current.get("nombre") or "")).strip()
    if not 2 <= len(name) <= 150:
        raise ValueError("El nombre del producto debe tener entre 2 y 150 caracteres.")
    try:
        price = Decimal(str(payload.get("precio", current.get("precio") or "")))
    except (InvalidOperation, TypeError):
        raise ValueError("El precio debe ser un número mayor que cero.")
    if not price.is_finite() or price <= 0:
        raise ValueError("El precio debe ser mayor que cero.")

    category_value = payload.get("categoria", current.get("categoria"))
    if isinstance(category_value, dict):
        category_id = category_value.get("id")
    else:
        category_id = category_value
    try:
        category_id = int(category_id)
    except (TypeError, ValueError):
        raise ValueError("La categoría es obligatoria.")

    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT id_categoria FROM categorias WHERE id_categoria = %s AND activo = 1",
            [category_id],
        )
        if cursor.fetchone() is None:
            raise ValueError("La categoría seleccionada no existe o no está disponible.")

    sizes_value = payload.get("tallas", current.get("tallas"))
    sizes = _get_sizes(sizes_value, payload.get("stockTotal", current.get("stockTotal", 0)))
    if not sizes:
        raise ValueError("Debes registrar al menos una talla válida.")

    return {
        "nombre": name,
        "descripcion": payload.get("descripcion", current.get("descripcion")),
        "descripcion_corta": payload.get("descripcionCorta", current.get("descripcionCorta")),
        "precio": price,
        "imagen": payload.get("imagen", current.get("imagen")),
        "categoria_id": category_id,
        "tallas": sizes,
        "stock_total": sum(size["cantidad"] for size in sizes),
    }


def _sync_sizes(cursor, product_id, sizes):
    cursor.execute("DELETE FROM producto_tallas WHERE producto_id = %s", [product_id])
    for size in sizes:
        cursor.execute(
            "SELECT id_talla FROM tallas WHERE LOWER(nombre) = LOWER(%s) LIMIT 1",
            [size["talla"]],
        )
        row = cursor.fetchone()
        if row is None:
            cursor.execute("INSERT INTO tallas (nombre) VALUES (%s)", [size["talla"]])
            talla_id = cursor.lastrowid
        else:
            talla_id = row[0]
        cursor.execute(
            "INSERT INTO producto_tallas (producto_id, talla_id, cantidad) VALUES (%s, %s, %s)",
            [product_id, talla_id, size["cantidad"]],
        )


@csrf_exempt
def categories(request, category_id=None):
    if request.method == "GET":
        where = "WHERE id_categoria = %s" if category_id is not None else ""
        if category_id is not None:
            params = [category_id]
        else:
            params = []
            if request.path.endswith("/activas"):
                where = "WHERE activo = 1"
        with connection.cursor() as cursor:
            cursor.execute(
                f"SELECT id_categoria, tipo_categoria, descripcion, activo FROM categorias {where} ORDER BY id_categoria",
                params,
            )
            result = [_category(row) for row in rows_as_dicts(cursor)]
        if category_id is not None:
            return JsonResponse(result[0], safe=False) if result else error("La categoría no existe.", 404)
        return JsonResponse(result, safe=False)

    if request.method not in {"POST", "PUT", "DELETE"}:
        return error("Método no permitido.", 405)
    if request.method == "DELETE":
        with connection.cursor() as cursor:
            cursor.execute("UPDATE categorias SET activo = 0 WHERE id_categoria = %s", [category_id])
            return JsonResponse({}, status=204) if cursor.rowcount else error("La categoría no existe.", 404)

    payload = json_payload(request)
    if payload is None:
        return error("El cuerpo de la solicitud debe ser JSON válido.", 400)
    try:
        with transaction.atomic():
            with connection.cursor() as cursor:
                if request.method == "POST":
                    name = _normalize_category(payload.get("tipoCategoria"))
                    cursor.execute(
                        "INSERT INTO categorias (tipo_categoria, descripcion, activo) VALUES (%s, %s, %s)",
                        [name, payload.get("descripcion"), payload.get("activo", True)],
                    )
                    category_id = cursor.lastrowid
                else:
                    cursor.execute(
                        "SELECT id_categoria, tipo_categoria, descripcion, activo FROM categorias WHERE id_categoria = %s",
                        [category_id],
                    )
                    rows = rows_as_dicts(cursor)
                    if not rows:
                        return error("La categoría no existe.", 404)
                    current = rows[0]
                    name = _normalize_category(payload.get("tipoCategoria", current["tipo_categoria"]))
                    description = payload.get("descripcion", current["descripcion"])
                    cursor.execute(
                        "UPDATE categorias SET tipo_categoria = %s, descripcion = %s WHERE id_categoria = %s",
                        [name, description, category_id],
                    )
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT id_categoria, tipo_categoria, descripcion, activo FROM categorias WHERE id_categoria = %s",
                [category_id],
            )
            result = _category(rows_as_dicts(cursor)[0])
        return JsonResponse(result, status=201 if request.method == "POST" else 200)
    except ValueError as exc:
        return error(str(exc), 400)
    except IntegrityError:
        return error("Ya existe una categoría con ese nombre.", 409)


@csrf_exempt
def sizes(request):
    if request.method != "GET":
        return error("Método no permitido.", 405)
    with connection.cursor() as cursor:
        cursor.execute("SELECT id_talla, nombre FROM tallas")
        result = rows_as_dicts(cursor)
    order = {"XS": 0, "S": 1, "M": 2, "L": 3, "XL": 4, "ÚNICA": 5, "UNICA": 5}
    result.sort(key=lambda size: (order.get(size["nombre"].strip().upper(), 99), size["nombre"]))
    return JsonResponse([{"id": row["id_talla"], "idTalla": row["id_talla"], "nombre": row["nombre"]} for row in result], safe=False)


@csrf_exempt
def document_types(request):
    if request.method != "GET":
        return error("Método no permitido.", 405)
    with connection.cursor() as cursor:
        cursor.execute("SELECT id_tipo, tipo FROM tipo_documentos ORDER BY id_tipo")
        result = rows_as_dicts(cursor)
    return JsonResponse([{"idTipo": row["id_tipo"], "tipo": row["tipo"]} for row in result], safe=False)


@csrf_exempt
def products(request, product_id=None, action=None, category_id=None):
    if action in {"activar", "desactivar"} and request.method == "PUT":
        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE productos SET activo = %s WHERE id_producto = %s",
                [action == "activar", product_id],
            )
        return JsonResponse({}, status=200)

    if product_id is not None and request.method == "GET":
        product = _product_by_id(product_id)
        return JsonResponse(product) if product else error("El producto no existe.", 404)

    if request.method == "GET":
        if request.path.endswith("/activos"):
            result = _products("p.activo = 1")
        elif request.path.endswith("/inactivos"):
            result = _products("p.activo = 0")
        elif category_id is not None:
            result = _products("p.categoria_id = %s", [category_id])
        elif request.path.endswith("/buscar"):
            term = request.GET.get("nombre", "").strip()
            result = _products("LOWER(p.nombre) LIKE LOWER(%s)", [f"%{term}%"])
        else:
            result = _products()
        return JsonResponse(result, safe=False)

    if request.method not in {"POST", "PUT", "DELETE"} or (request.method != "POST" and product_id is None):
        return error("Método no permitido.", 405)
    if request.method == "DELETE":
        with connection.cursor() as cursor:
            cursor.execute("UPDATE productos SET activo = 0 WHERE id_producto = %s", [product_id])
        return JsonResponse({}, status=204) if cursor.rowcount else error("El producto no existe.", 404)

    payload = json_payload(request)
    if payload is None:
        return error("El cuerpo de la solicitud debe ser JSON válido.", 400)
    try:
        with transaction.atomic():
            current = {}
            if product_id is not None:
                current = _product_by_id(product_id)
                if current is None:
                    return error("El producto no existe.", 404)
            data = _product_payload(payload, current)
            with connection.cursor() as cursor:
                if product_id is None:
                    cursor.execute(
                        """
                        INSERT INTO productos
                            (nombre, descripcion, descripcion_corta, precio, stock_total, imagen, categoria_id, tallas, activo)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 1)
                        """,
                        [
                            data["nombre"], data["descripcion"], data["descripcion_corta"],
                            data["precio"], data["stock_total"], data["imagen"],
                            data["categoria_id"], json.dumps(data["tallas"], ensure_ascii=False),
                        ],
                    )
                    product_id = cursor.lastrowid
                else:
                    cursor.execute(
                        """
                        UPDATE productos
                        SET nombre = %s, descripcion = %s, descripcion_corta = %s,
                            precio = %s, stock_total = %s, imagen = %s,
                            categoria_id = %s, tallas = %s
                        WHERE id_producto = %s
                        """,
                        [
                            data["nombre"], data["descripcion"], data["descripcion_corta"],
                            data["precio"], data["stock_total"], data["imagen"],
                            data["categoria_id"], json.dumps(data["tallas"], ensure_ascii=False), product_id,
                        ],
                    )
                _sync_sizes(cursor, product_id, data["tallas"])
        return JsonResponse(_product_by_id(product_id), status=201 if request.method == "POST" else 200)
    except ValueError as exc:
        return error(str(exc), 400)
    except IntegrityError:
        return error("No se pudo guardar el producto por una restricción de datos.", 400)


@csrf_exempt
def product_images(request, filename=None):
    if request.method == "GET" and filename is not None:
        if not IMAGE_NAME_PATTERN.fullmatch(filename):
            return error("La imagen no existe.", 404)
        path = (Path(settings.PRODUCT_IMAGE_DIR) / filename).resolve()
        root = Path(settings.PRODUCT_IMAGE_DIR).resolve()
        if path.parent != root or not path.is_file():
            return error("La imagen no existe.", 404)
        return FileResponse(path.open("rb"))

    if request.method != "POST":
        return error("Método no permitido.", 405)
    image = request.FILES.get("imagen")
    if image is None or image.size == 0:
        return error("Selecciona una imagen.", 400)
    if image.size > 5 * 1024 * 1024:
        return error("La imagen no puede superar los 5 MB.", 400)
    extension = IMAGE_TYPES.get(image.content_type or "")
    if extension is None:
        return error("Solo se permiten imágenes JPG, PNG, WEBP o GIF.", 400)

    directory = Path(settings.PRODUCT_IMAGE_DIR)
    directory.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4()}{extension}"
    destination = directory / filename
    with destination.open("wb") as target:
        for chunk in image.chunks():
            target.write(chunk)
    return JsonResponse({"url": f"/api/productos/imagenes/{filename}"})
