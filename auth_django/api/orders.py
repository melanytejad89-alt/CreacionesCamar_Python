import json
from decimal import Decimal

from django.db import IntegrityError, connection, transaction
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from .catalog import _get_sizes, _product_by_id
from .common import error, json_payload, rows_as_dicts
from .users import user_by_id


VALID_STATES = {"pendiente", "confirmado", "enviado", "entregado", "cancelado"}
ALLOWED_TRANSITIONS = {
    "pendiente": {"confirmado", "cancelado"},
    "confirmado": {"enviado", "cancelado"},
    "enviado": {"entregado"},
    "entregado": set(),
    "cancelado": set(),
}


def _validate_transition(current, requested):
    new_state = str(requested or "").strip().lower()
    if new_state not in VALID_STATES:
        raise ValueError("El estado del pedido no es válido")
    current_state = str(current or "pendiente").strip().lower()
    if current_state != new_state and new_state not in ALLOWED_TRANSITIONS.get(current_state, set()):
        raise ValueError("La transición de estado del pedido no es válida")
    return new_state


def _order_by_id(order_id):
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT p.id_pedido, p.fecha_pedido, p.total, p.estado, p.pais, p.ciudad,
                   p.direccion, p.codigo_postal, p.usuario_id, p.metodo_pago_id,
                   mp.nombre AS metodo_pago_nombre
            FROM pedidos p
            LEFT JOIN metodos_pago mp ON mp.id_metodo_pago = p.metodo_pago_id
            WHERE p.id_pedido = %s
            """,
            [order_id],
        )
        orders = rows_as_dicts(cursor)
        if not orders:
            return None
        order = orders[0]
        cursor.execute(
            """
            SELECT dp.id_detalle, dp.producto_id, dp.cantidad, dp.precio_unitario,
                   dp.talla
            FROM detalle_pedidos dp
            WHERE dp.pedido_id = %s
            ORDER BY dp.id_detalle
            """,
            [order_id],
        )
        details = rows_as_dicts(cursor)

    return {
        "id": order["id_pedido"],
        "fechaPedido": order["fecha_pedido"],
        "total": order["total"],
        "estado": order["estado"],
        "pais": order["pais"],
        "ciudad": order["ciudad"],
        "direccion": order["direccion"],
        "codigoPostal": order["codigo_postal"],
        "usuario": user_by_id(order["usuario_id"]),
        "metodoPago": (
            {"id": order["metodo_pago_id"], "nombre": order["metodo_pago_nombre"]}
            if order["metodo_pago_id"] is not None
            else None
        ),
        "detalles": [
            {
                "id": detail["id_detalle"],
                "producto": _product_by_id(detail["producto_id"]),
                "cantidad": detail["cantidad"],
                "precioUnitario": detail["precio_unitario"],
                "talla": detail["talla"],
            }
            for detail in details
        ],
    }


def _all_orders(where="", params=None):
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT id_pedido FROM pedidos"
            + (f" WHERE {where}" if where else "")
            + " ORDER BY fecha_pedido DESC, id_pedido DESC",
            params or [],
        )
        order_ids = [row[0] for row in cursor.fetchall()]
    return [_order_by_id(order_id) for order_id in order_ids]


def _adjust_stock(cursor, product_id, requested_size, quantity, restore=False):
    cursor.execute(
        "SELECT tallas, stock_total FROM productos WHERE id_producto = %s FOR UPDATE",
        [product_id],
    )
    product_row = cursor.fetchone()
    if product_row is None:
        raise ValueError("El producto del pedido no existe")

    cursor.execute(
        """
        SELECT pt.talla_id, pt.cantidad, t.nombre
        FROM producto_tallas pt
        JOIN tallas t ON t.id_talla = pt.talla_id
        WHERE pt.producto_id = %s AND LOWER(t.nombre) = LOWER(%s)
        FOR UPDATE
        """,
        [product_id, requested_size],
    )
    relation = cursor.fetchone()
    if relation is not None:
        size_id, available, size_name = relation
        updated = available + quantity if restore else available - quantity
        if updated < 0:
            raise ValueError(f"No hay stock suficiente para la talla {size_name}")
        cursor.execute(
            "UPDATE producto_tallas SET cantidad = %s WHERE producto_id = %s AND talla_id = %s",
            [updated, product_id, size_id],
        )
        cursor.execute(
            "SELECT COALESCE(SUM(cantidad), 0) FROM producto_tallas WHERE producto_id = %s",
            [product_id],
        )
        total_stock = cursor.fetchone()[0]
        sizes = _get_sizes(product_row[0], product_row[1])
        for size in sizes:
            if size["talla"].casefold() == size_name.casefold():
                size["cantidad"] = updated
                break
        cursor.execute(
            "UPDATE productos SET tallas = %s, stock_total = %s WHERE id_producto = %s",
            [json.dumps(sizes, ensure_ascii=False), total_stock, product_id],
        )
        return

    sizes = _get_sizes(product_row[0], product_row[1])
    matching = next((size for size in sizes if size["talla"].casefold() == str(requested_size).strip().casefold()), None)
    if matching is None:
        raise ValueError("La talla seleccionada no existe")
    updated = matching["cantidad"] + quantity if restore else matching["cantidad"] - quantity
    if updated < 0:
        raise ValueError(f"No hay stock suficiente para la talla {matching['talla']}")
    matching["cantidad"] = updated
    cursor.execute(
        "UPDATE productos SET tallas = %s, stock_total = %s WHERE id_producto = %s",
        [json.dumps(sizes, ensure_ascii=False), sum(size["cantidad"] for size in sizes), product_id],
    )


def _resolve_order_references(cursor, payload):
    country = str(payload.get("pais") or "").strip()
    city = str(payload.get("ciudad") or "").strip()
    address = str(payload.get("direccion") or "").strip()
    if not country or not city:
        raise ValueError("El país y la ciudad son obligatorios")
    if not address:
        raise ValueError("La dirección de entrega es obligatoria")

    cursor.execute("SELECT id_pais FROM paises WHERE LOWER(nombre) = LOWER(%s)", [country])
    country_row = cursor.fetchone()
    if country_row is None:
        raise ValueError("El país seleccionado no está disponible")
    cursor.execute(
        """
        SELECT c.id_ciudad, p.nombre
        FROM ciudades c JOIN paises p ON p.id_pais = c.pais_id
        WHERE LOWER(c.nombre) = LOWER(%s) AND LOWER(p.nombre) = LOWER(%s)
        """,
        [city, country],
    )
    city_row = cursor.fetchone()
    if city_row is None:
        raise ValueError("La ciudad no pertenece al país seleccionado")

    method_name = str(payload.get("metodoPagoNombre") or "").strip()
    method_id = None
    if method_name:
        cursor.execute(
            "SELECT id_metodo_pago FROM metodos_pago WHERE LOWER(nombre) = LOWER(%s) AND activo = 1",
            [method_name],
        )
        method_row = cursor.fetchone()
        if method_row is None:
            raise ValueError("El método de pago no está disponible")
        method_id = method_row[0]
    return country_row[0], city_row[0], method_id, country_row, city_row


def _create_order(payload):
    user_data = payload.get("usuario")
    user_id = user_data.get("id") if isinstance(user_data, dict) else payload.get("usuarioId")
    if user_id is None:
        raise ValueError("El usuario del pedido es obligatorio")
    try:
        user_id = int(user_id)
    except (TypeError, ValueError):
        raise ValueError("El usuario del pedido es obligatorio")
    user = user_by_id(user_id)
    if user is None or not user["activo"]:
        raise ValueError("El usuario del pedido no existe o está inactivo")

    details = payload.get("detalles")
    if not isinstance(details, list) or not details:
        raise ValueError("El pedido debe tener al menos un producto")

    with transaction.atomic():
        with connection.cursor() as cursor:
            country_id, city_id, method_id, _, _ = _resolve_order_references(cursor, payload)
            normalized_details = []
            subtotal = Decimal("0")
            for detail in details:
                product_ref = detail.get("producto") if isinstance(detail, dict) else None
                product_id = product_ref.get("id") if isinstance(product_ref, dict) else None
                try:
                    product_id = int(product_id)
                    quantity = int(detail.get("cantidad"))
                except (TypeError, ValueError, AttributeError):
                    raise ValueError("Cada detalle debe tener un producto válido y una cantidad válida")
                size = str(detail.get("talla") or "").strip()
                if quantity <= 0:
                    raise ValueError("La cantidad del producto debe ser mayor que cero")
                if not size:
                    raise ValueError("Cada detalle debe tener una talla válida")
                cursor.execute(
                    "SELECT precio, activo FROM productos WHERE id_producto = %s FOR UPDATE",
                    [product_id],
                )
                product = cursor.fetchone()
                if product is None:
                    raise ValueError("El producto no existe")
                if not product[1]:
                    raise ValueError("El producto seleccionado no está disponible")
                price = Decimal(str(product[0]))
                _adjust_stock(cursor, product_id, size, quantity)
                normalized_details.append((product_id, quantity, price, size))
                subtotal += price * quantity

            total = subtotal + Decimal("12000")
            cursor.execute(
                """
                INSERT INTO pedidos
                    (usuario_id, total, estado, pais, ciudad, direccion, codigo_postal,
                     pais_id, ciudad_id, metodo_pago_id)
                VALUES (%s, %s, 'pendiente', %s, %s, %s, %s, %s, %s, %s)
                """,
                [
                    user_id, total, payload["pais"].strip(), payload["ciudad"].strip(),
                    payload["direccion"].strip(), payload.get("codigoPostal"),
                    country_id, city_id, method_id,
                ],
            )
            order_id = cursor.lastrowid
            for product_id, quantity, price, size in normalized_details:
                cursor.execute(
                    """
                    INSERT INTO detalle_pedidos
                        (pedido_id, producto_id, cantidad, precio_unitario, talla)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    [order_id, product_id, quantity, price, size],
                )
    return order_id


@csrf_exempt
def order_collection(request):
    if request.method == "GET":
        return JsonResponse(_all_orders(), safe=False)
    if request.method != "POST":
        return error("Método no permitido.", 405)
    payload = json_payload(request)
    if payload is None:
        return error("El cuerpo de la solicitud debe ser JSON válido.", 400)
    try:
        order_id = _create_order(payload)
        return JsonResponse(_order_by_id(order_id), status=201)
    except ValueError as exc:
        return error(str(exc), 400)
    except IntegrityError:
        return error("No se pudo guardar el pedido por una restricción de datos.", 400)


@csrf_exempt
def orders_by_filter(request, filter_name, value):
    if request.method != "GET":
        return error("Método no permitido.", 405)
    if filter_name == "usuario":
        try:
            value = int(value)
        except ValueError:
            return error("El usuario del pedido no es válido.", 400)
        result = _all_orders("usuario_id = %s", [value])
    elif filter_name == "estado":
        result = _all_orders("LOWER(estado) = LOWER(%s)", [value])
    else:
        return error("Filtro de pedidos no válido.", 404)
    return JsonResponse(result, safe=False)


@csrf_exempt
def order_detail(request, order_id, action=None, state=None):
    if action == "estado" and request.method == "PUT":
        try:
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute("SELECT estado FROM pedidos WHERE id_pedido = %s FOR UPDATE", [order_id])
                    row = cursor.fetchone()
                    if row is not None:
                        new_state = _validate_transition(row[0], state)
                        cursor.execute("UPDATE pedidos SET estado = %s WHERE id_pedido = %s", [new_state, order_id])
            return JsonResponse({}, status=200)
        except ValueError as exc:
            return error(str(exc), 400)

    if action == "cancelar" and request.method == "PUT":
        payload = json_payload(request)
        if payload is None:
            return error("El cuerpo de la solicitud debe ser JSON válido.", 400)
        try:
            user_id = int(payload.get("usuarioId"))
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT usuario_id, estado FROM pedidos WHERE id_pedido = %s FOR UPDATE",
                        [order_id],
                    )
                    row = cursor.fetchone()
                    if row is None:
                        raise ValueError("El pedido no existe")
                    if row[0] != user_id:
                        raise ValueError("No puedes cancelar este pedido")
                    _validate_transition(row[1], "cancelado")
                    cursor.execute(
                        "SELECT producto_id, cantidad, talla FROM detalle_pedidos WHERE pedido_id = %s",
                        [order_id],
                    )
                    for product_id, quantity, size in cursor.fetchall():
                        _adjust_stock(cursor, product_id, size, quantity, restore=True)
                    cursor.execute("UPDATE pedidos SET estado = 'cancelado' WHERE id_pedido = %s", [order_id])
            return JsonResponse(_order_by_id(order_id))
        except (TypeError, ValueError) as exc:
            return error(str(exc) or "El usuario del pedido es obligatorio", 400)

    if action is not None:
        return error("Método no permitido.", 405)
    if request.method == "GET":
        order = _order_by_id(order_id)
        return JsonResponse(order) if order else error("El pedido no existe.", 404)
    if request.method == "DELETE":
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM pedidos WHERE id_pedido = %s", [order_id])
        return JsonResponse({}, status=204)
    if request.method != "PUT":
        return error("Método no permitido.", 405)

    payload = json_payload(request)
    if payload is None:
        return error("El cuerpo de la solicitud debe ser JSON válido.", 400)
    try:
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("SELECT estado FROM pedidos WHERE id_pedido = %s FOR UPDATE", [order_id])
                row = cursor.fetchone()
                if row is None:
                    return error("El pedido no existe.", 404)
                state_value = row[0]
                if payload.get("estado") is not None:
                    state_value = _validate_transition(state_value, payload["estado"])
                cursor.execute(
                    """
                    UPDATE pedidos
                    SET estado = %s,
                        pais = COALESCE(%s, pais),
                        ciudad = COALESCE(%s, ciudad),
                        direccion = COALESCE(%s, direccion),
                        codigo_postal = COALESCE(%s, codigo_postal)
                    WHERE id_pedido = %s
                    """,
                    [
                        state_value, payload.get("pais"), payload.get("ciudad"),
                        payload.get("direccion"), payload.get("codigoPostal"), order_id,
                    ],
                )
        return JsonResponse(_order_by_id(order_id))
    except ValueError as exc:
        return error(str(exc), 400)
