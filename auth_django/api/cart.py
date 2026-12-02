from django.db import IntegrityError, connection
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from .catalog import _product_by_id
from .common import error, json_payload
from .users import user_by_id


def _item_by_id(item_id):
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT id, usuario_id, producto_id, cantidad, talla FROM carrito_items WHERE id = %s",
            [item_id],
        )
        row = cursor.fetchone()
    if row is None:
        return None
    return {
        "id": row[0],
        "usuario": user_by_id(row[1]),
        "producto": _product_by_id(row[2]),
        "cantidad": row[3],
        "talla": row[4],
    }


def _items_for_user(user_id):
    with connection.cursor() as cursor:
        cursor.execute("SELECT id FROM carrito_items WHERE usuario_id = %s ORDER BY id", [user_id])
        item_ids = [row[0] for row in cursor.fetchall()]
    return [_item_by_id(item_id) for item_id in item_ids]


def _required_ids(payload):
    user_ref = payload.get("usuario")
    product_ref = payload.get("producto")
    user_id = user_ref.get("id") if isinstance(user_ref, dict) else payload.get("usuarioId")
    product_id = product_ref.get("id") if isinstance(product_ref, dict) else payload.get("productoId")
    try:
        user_id = int(user_id)
        product_id = int(product_id)
        quantity = int(payload.get("cantidad"))
    except (TypeError, ValueError):
        raise ValueError("Usuario, producto y cantidad son obligatorios.")
    if quantity <= 0:
        raise ValueError("La cantidad debe ser mayor que cero.")
    return user_id, product_id, quantity


@csrf_exempt
def cart_collection(request):
    if request.method != "POST":
        return error("Método no permitido.", 405)
    payload = json_payload(request)
    if payload is None:
        return error("El cuerpo de la solicitud debe ser JSON válido.", 400)
    try:
        user_id, product_id, quantity = _required_ids(payload)
        if user_by_id(user_id) is None:
            return error("El usuario no existe.", 400)
        if _product_by_id(product_id) is None:
            return error("El producto no existe.", 400)
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO carrito_items (usuario_id, producto_id, cantidad, talla) VALUES (%s, %s, %s, %s)",
                [user_id, product_id, quantity, payload.get("talla")],
            )
            item_id = cursor.lastrowid
        return JsonResponse(_item_by_id(item_id), status=201)
    except ValueError as exc:
        return error(str(exc), 400)
    except IntegrityError:
        return error("El producto ya está en el carrito con esa talla.", 409)


@csrf_exempt
def cart_by_filter(request, filter_name, value=None):
    if request.method != "GET":
        return error("Método no permitido.", 405)
    if filter_name == "id":
        item = _item_by_id(value)
        return JsonResponse(item) if item else error("El elemento del carrito no existe.", 404)
    if filter_name == "usuario":
        try:
            user_id = int(value)
        except ValueError:
            return error("El usuario no es válido.", 400)
        return JsonResponse(_items_for_user(user_id), safe=False)
    if filter_name == "buscar":
        try:
            user_id = int(request.GET.get("usuarioId", ""))
            product_id = int(request.GET.get("productoId", ""))
        except ValueError:
            return error("Usuario y producto son obligatorios.", 400)
        size = request.GET.get("talla", "")
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT id FROM carrito_items
                WHERE usuario_id = %s AND producto_id = %s AND talla <=> %s
                LIMIT 1
                """,
                [user_id, product_id, size],
            )
            row = cursor.fetchone()
        item = _item_by_id(row[0]) if row else None
        return JsonResponse(item) if item else error("El elemento del carrito no existe.", 404)
    return error("Ruta del carrito no válida.", 404)


@csrf_exempt
def cart_item(request, item_id=None, user_id=None):
    if user_id is not None:
        if request.method == "GET":
            return JsonResponse(_items_for_user(user_id), safe=False)
        if request.method == "DELETE":
            with connection.cursor() as cursor:
                cursor.execute("DELETE FROM carrito_items WHERE usuario_id = %s", [user_id])
            return JsonResponse({}, status=204)
        return error("Método no permitido.", 405)
    if item_id is None:
        return error("Elemento del carrito no válido.", 404)

    if request.method == "PUT":
        try:
            quantity = int(request.GET.get("cantidad", ""))
        except ValueError:
            return error("La cantidad debe ser un número entero.", 400)
        if quantity <= 0:
            return error("La cantidad debe ser mayor que cero.", 400)
        with connection.cursor() as cursor:
            cursor.execute("UPDATE carrito_items SET cantidad = %s WHERE id = %s", [quantity, item_id])
            exists = cursor.rowcount > 0
        item = _item_by_id(item_id) if exists else None
        return JsonResponse(item) if item else error("El elemento del carrito no existe.", 404)

    if request.method == "DELETE":
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM carrito_items WHERE id = %s", [item_id])
            deleted = cursor.rowcount > 0
        return JsonResponse({}, status=204) if deleted else error("El elemento del carrito no existe.", 404)
    return error("Método no permitido.", 405)
