import base64
import json
from decimal import Decimal, InvalidOperation
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

from django.conf import settings
from django.core import signing
from django.db import IntegrityError, connection, transaction
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from accounts.views import TOKEN_SALT

from .catalog import _get_sizes, _product_by_id
from .common import error, json_payload, rows_as_dicts
from .users import PHONE_PATTERN, user_by_id


STAFF_ROLES = {"admin", "empleado"}
PAYPAL_CURRENCY = "COP"
VALID_STATES = {"pendiente", "confirmado", "enviado", "entregado", "cancelado"}
ALLOWED_TRANSITIONS = {
    "pendiente": {"confirmado", "cancelado"},
    "confirmado": {"enviado", "cancelado"},
    "enviado": {"entregado"},
    "entregado": set(),
    "cancelado": set(),
}


def _authenticated_user(request):
    scheme, separator, token = request.headers.get("Authorization", "").partition(" ")
    if not separator or scheme.lower() != "bearer" or not token:
        return None
    try:
        payload = signing.loads(token, salt=TOKEN_SALT, max_age=settings.AUTH_TOKEN_MAX_AGE)
    except signing.BadSignature:
        return None
    if not isinstance(payload, dict) or type(payload.get("id")) is not int:
        return None
    user = user_by_id(payload["id"])
    return user if user and user["activo"] else None


def _is_staff(user):
    return user["rol"] in STAFF_ROLES


def _positive_integer(value, message):
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ValueError(message)
    if isinstance(value, str) and not value.strip().isdigit():
        raise ValueError(message)
    try:
        result = int(value)
    except (TypeError, ValueError):
        raise ValueError(message)
    if result <= 0:
        raise ValueError(message)
    return result


def _validate_delivery_fields(payload):
    fields = (
        ("pais", "El país", "Selecciona un país para la entrega.", 100),
        ("ciudad", "La ciudad", "Selecciona una ciudad para la entrega.", 100),
        ("direccion", "La dirección de entrega", "Escribe la dirección de entrega.", 255),
    )
    result = {}
    for key, label, required_message, max_length in fields:
        value = payload.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(required_message)
        value = value.strip()
        if len(value) > max_length:
            raise ValueError(f"{label} es demasiado largo. Usa máximo {max_length} caracteres.")
        result[key] = value

    postal_code = payload.get("codigoPostal")
    if postal_code is not None and not isinstance(postal_code, str):
        raise ValueError("Revisa el código postal: debe ser texto.")
    postal_code = postal_code.strip() if postal_code is not None else None
    if postal_code and len(postal_code) > 20:
        raise ValueError("El código postal es demasiado largo. Usa máximo 20 caracteres.")
    result["codigoPostal"] = postal_code or None
    return result


def _validate_transition(current, requested):
    new_state = str(requested or "").strip().lower()
    if new_state not in VALID_STATES:
        raise ValueError("El estado del pedido no es válido")
    current_state = str(current or "pendiente").strip().lower()
    if current_state != new_state and new_state not in ALLOWED_TRANSITIONS.get(current_state, set()):
        raise ValueError("La transición de estado del pedido no es válida")
    return new_state


def _paypal_sandbox_configured():
    api_url = urlsplit(settings.PAYPAL_API_URL)
    return (
        bool(settings.PAYPAL_CLIENT_ID)
        and bool(settings.PAYPAL_CLIENT_SECRET)
        and api_url.scheme == "https"
        and api_url.hostname == "api-m.sandbox.paypal.com"
    )


class PayPalServiceError(Exception):
    pass


def _paypal_json_response(request):
    try:
        with urlopen(request, timeout=10) as response:
            result = json.loads(response.read())
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise PayPalServiceError("No se pudo completar la solicitud con PayPal.") from exc
    if not isinstance(result, dict):
        raise PayPalServiceError("PayPal devolvió una respuesta inválida.")
    return result


def _paypal_access_token():
    credentials = f"{settings.PAYPAL_CLIENT_ID}:{settings.PAYPAL_CLIENT_SECRET}".encode("utf-8")
    request = Request(
        f"{settings.PAYPAL_API_URL}/v1/oauth2/token",
        data=b"grant_type=client_credentials",
        headers={
            "Authorization": f"Basic {base64.b64encode(credentials).decode('ascii')}",
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        },
    )
    response = _paypal_json_response(request)
    access_token = response.get("access_token")
    if not isinstance(access_token, str) or not access_token:
        raise PayPalServiceError("PayPal no entregó un token de acceso válido.")
    return access_token


def _paypal_api_request(path, payload=None, method="POST"):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = Request(
        f"{settings.PAYPAL_API_URL}{path}",
        data=data,
        headers={
            "Authorization": f"Bearer {_paypal_access_token()}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method=method,
    )
    return _paypal_json_response(request)


def _paypal_return_url(order_id, cancelled=False):
    parts = urlsplit(settings.PAYPAL_RETURN_URL)
    query = parse_qsl(parts.query, keep_blank_values=True)
    query.append(("pedido", str(order_id)))
    if cancelled:
        query.append(("cancelado", "1"))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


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
    user_id = _positive_integer(user_id, "No pudimos verificar tu cuenta. Inicia sesión nuevamente.")
    user = user_by_id(user_id)
    if user is None or not user["activo"]:
        raise ValueError("El usuario del pedido no existe o está inactivo")
    registered_phone = str(user.get("telefono") or "").strip()
    if not PHONE_PATTERN.fullmatch(registered_phone):
        raise ValueError(
            "Tu perfil no tiene un teléfono válido. Actualízalo desde tu perfil para continuar con la compra."
        )

    delivery = _validate_delivery_fields(payload)
    details = payload.get("detalles")
    if not isinstance(details, list) or not details:
        raise ValueError("El pedido debe tener al menos un producto")

    with transaction.atomic():
        with connection.cursor() as cursor:
            country_id, city_id, method_id, _, _ = _resolve_order_references(
                cursor,
                {**payload, **delivery},
            )
            normalized_details = []
            subtotal = Decimal("0")
            for detail in details:
                product_ref = detail.get("producto") if isinstance(detail, dict) else None
                product_id = product_ref.get("id") if isinstance(product_ref, dict) else None
                try:
                    product_id = _positive_integer(
                        product_id,
                        "Revisa los productos de tu pedido e inténtalo de nuevo.",
                    )
                    quantity = _positive_integer(
                        detail.get("cantidad"),
                        "Revisa la cantidad de cada producto: debe ser un número entero mayor que cero.",
                    )
                except AttributeError:
                    raise ValueError("Revisa los productos de tu pedido e inténtalo de nuevo.")
                size = str(detail.get("talla") or "").strip()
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
                    user_id, total, delivery["pais"], delivery["ciudad"],
                    delivery["direccion"], delivery["codigoPostal"],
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
        user = _authenticated_user(request)
        if user is None:
            return error("Debes iniciar sesión para consultar los pedidos.", 401)
        if not _is_staff(user):
            return error("No tienes permiso para consultar todos los pedidos.", 403)
        return JsonResponse(_all_orders(), safe=False)
    if request.method != "POST":
        return error("Método no permitido.", 405)
    user = _authenticated_user(request)
    if user is None:
        return error("Debes iniciar sesión para crear un pedido.", 401)
    payload = json_payload(request)
    if payload is None:
        return error("El cuerpo de la solicitud debe ser JSON válido.", 400)
    payload["usuario"] = {"id": user["id"]}
    payload.pop("usuarioId", None)
    try:
        order_id = _create_order(payload)
        return JsonResponse(_order_by_id(order_id), status=201)
    except ValueError as exc:
        return error(str(exc), 400)
    except IntegrityError:
        return error("No se pudo guardar el pedido por una restricción de datos.", 400)


def _release_unpaid_order(order_id):
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("SELECT estado FROM pedidos WHERE id_pedido = %s FOR UPDATE", [order_id])
            row = cursor.fetchone()
            if row is None or str(row[0]).lower() != "pendiente":
                return
            cursor.execute(
                "SELECT producto_id, cantidad, talla FROM detalle_pedidos WHERE pedido_id = %s",
                [order_id],
            )
            for product_id, quantity, size in cursor.fetchall():
                _adjust_stock(cursor, product_id, size, quantity, restore=True)
            cursor.execute("UPDATE pedidos SET estado = 'cancelado' WHERE id_pedido = %s", [order_id])


@csrf_exempt
def start_paypal_payment(request):
    if request.method != "POST":
        return error("Método no permitido.", 405)
    user = _authenticated_user(request)
    if user is None:
        return error("Debes iniciar sesión para pagar un pedido con PayPal.", 401)
    if not _paypal_sandbox_configured():
        return error(
            "PayPal no está configurado. Completa PAYPAL_CLIENT_ID y "
            "PAYPAL_CLIENT_SECRET en auth_django/.env y reinicia Django.",
            503,
        )

    payload = json_payload(request)
    if not isinstance(payload, dict):
        return error("El cuerpo de la solicitud debe ser JSON válido.", 400)
    payload["usuario"] = {"id": user["id"]}
    payload.pop("usuarioId", None)
    payload["metodoPagoNombre"] = "PayPal"
    order_id = None
    try:
        order_id = _create_order(payload)
        order = _order_by_id(order_id)
        if order is None:
            raise PayPalServiceError("No se pudo recuperar el pedido recién creado.")
        reference = f"CC-{order_id}"
        amount_value = f"{Decimal(str(order['total'])):.2f}"
        paypal_order = _paypal_api_request(
            "/v2/checkout/orders",
            {
                "intent": "CAPTURE",
                "purchase_units": [
                    {
                        "reference_id": reference,
                        "custom_id": str(order_id),
                        "description": "Compra en Creaciones Camar",
                        "amount": {"currency_code": PAYPAL_CURRENCY, "value": amount_value},
                    }
                ],
                "application_context": {
                    "brand_name": "Creaciones Camar",
                    "user_action": "PAY_NOW",
                    "return_url": _paypal_return_url(order_id),
                    "cancel_url": _paypal_return_url(order_id, cancelled=True),
                },
            },
        )
        paypal_order_id = paypal_order.get("id")
        links = paypal_order.get("links")
        approval_url = None
        if isinstance(links, list):
            approval_url = next(
                (
                    link.get("href")
                    for link in links
                    if isinstance(link, dict)
                    and link.get("rel") in {"approve", "payer-action"}
                    and isinstance(link.get("href"), str)
                ),
                None,
            )
        try:
            approval_parts = urlsplit(approval_url) if approval_url else None
            approval_valid = (
                approval_parts is not None
                and approval_parts.scheme == "https"
                and approval_parts.port in (None, 443)
                and approval_parts.hostname in {"www.sandbox.paypal.com", "sandbox.paypal.com"}
            )
        except ValueError:
            approval_valid = False
        if (
            not isinstance(paypal_order_id, str)
            or paypal_order.get("status") != "CREATED"
            or not approval_url
            or not approval_valid
        ):
            raise PayPalServiceError("PayPal no devolvió un enlace de aprobación válido.")
    except ValueError as exc:
        return error(str(exc), 400)
    except IntegrityError:
        return error("No se pudo guardar el pedido por una restricción de datos.", 400)
    except PayPalServiceError as exc:
        if order_id is not None:
            _release_unpaid_order(order_id)
        return error(str(exc), 502)

    return JsonResponse(
        {
            "pedidoId": order_id,
            "approvalUrl": approval_url,
        },
        status=201,
    )


@csrf_exempt
def capture_paypal_payment(request, order_id):
    if request.method != "POST":
        return error("Método no permitido.", 405)
    user = _authenticated_user(request)
    if user is None:
        return error("Debes iniciar sesión para confirmar el pago de PayPal.", 401)
    if not _paypal_sandbox_configured():
        return error(
            "PayPal no está configurado. Completa PAYPAL_CLIENT_ID y "
            "PAYPAL_CLIENT_SECRET en auth_django/.env y reinicia Django.",
            503,
        )

    payload = json_payload(request)
    paypal_order_id = payload.get("paypalOrderId") if isinstance(payload, dict) else None
    if not isinstance(paypal_order_id, str) or not paypal_order_id.strip() or len(paypal_order_id) > 100:
        return error("La orden de PayPal no es válida.", 400)
    paypal_order_id = paypal_order_id.strip()

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT p.usuario_id, p.total, p.estado, mp.nombre
            FROM pedidos p
            LEFT JOIN metodos_pago mp ON mp.id_metodo_pago = p.metodo_pago_id
            WHERE p.id_pedido = %s
            """,
            [order_id],
        )
        order_row = cursor.fetchone()
    if order_row is None:
        return error("El pedido no existe.", 404)
    if order_row[0] != user["id"] and not _is_staff(user):
        return error("No tienes permiso para confirmar este pedido.", 403)
    if str(order_row[3] or "").lower() != "paypal":
        return error("El pedido no fue creado con PayPal.", 400)
    order_status = str(order_row[2]).lower()
    if order_status == "cancelado":
        return error("El pedido está cancelado y no puede pagarse.", 409)
    if order_status in {"confirmado", "enviado", "entregado"}:
        return JsonResponse({"estadoPago": "COMPLETED", "estadoPedido": order_status})
    if order_status != "pendiente":
        return error("El pedido no está disponible para pago.", 409)

    encoded_order_id = quote(paypal_order_id, safe="")
    try:
        paypal_order = _paypal_api_request(
            f"/v2/checkout/orders/{encoded_order_id}",
            method="GET",
        )
        if paypal_order.get("id") != paypal_order_id:
            return error("La orden consultada no coincide con la orden de PayPal.", 400)
        purchase_units = paypal_order.get("purchase_units")
        purchase_unit = next(
            (
                unit for unit in purchase_units
                if isinstance(unit, dict)
                and unit.get("reference_id") == f"CC-{order_id}"
                and unit.get("custom_id") == str(order_id)
            ),
            None,
        ) if isinstance(purchase_units, list) else None
        if purchase_unit is None:
            return error("La orden de PayPal no corresponde a este pedido.", 400)
        paypal_amount = purchase_unit.get("amount")
        try:
            amount_matches = (
                isinstance(paypal_amount, dict)
                and paypal_amount.get("currency_code") == PAYPAL_CURRENCY
                and Decimal(str(paypal_amount.get("value"))) == Decimal(str(order_row[1]))
            )
        except (InvalidOperation, TypeError, ValueError):
            amount_matches = False
        if not amount_matches:
            return error("El importe de la orden de PayPal no coincide con el pedido.", 400)
        if paypal_order.get("status") == "APPROVED":
            paypal_order = _paypal_api_request(
                f"/v2/checkout/orders/{encoded_order_id}/capture",
                {},
            )
    except PayPalServiceError as exc:
        return error(str(exc), 502)

    purchase_units = paypal_order.get("purchase_units")
    purchase_unit = next(
        (
            unit for unit in purchase_units
            if isinstance(unit, dict)
            and unit.get("reference_id") == f"CC-{order_id}"
            and unit.get("custom_id") == str(order_id)
        ),
        None,
    ) if isinstance(purchase_units, list) else None
    payments = purchase_unit.get("payments") if purchase_unit else None
    captures = payments.get("captures") if isinstance(payments, dict) else None
    capture = captures[0] if isinstance(captures, list) and captures and isinstance(captures[0], dict) else {}
    capture_amount = capture.get("amount")
    if not isinstance(capture_amount, dict):
        capture_amount = {}
    try:
        amount_matches = Decimal(str(capture_amount.get("value"))) == Decimal(str(order_row[1]))
    except (InvalidOperation, TypeError, ValueError):
        amount_matches = False
    if (
        paypal_order.get("status") != "COMPLETED"
        or capture.get("status") != "COMPLETED"
        or capture_amount.get("currency_code") != PAYPAL_CURRENCY
        or not amount_matches
    ):
        return error("PayPal no confirmó un pago con el importe y la moneda del pedido.", 409)

    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT estado FROM pedidos WHERE id_pedido = %s FOR UPDATE",
                [order_id],
            )
            current_order = cursor.fetchone()
            if current_order is None:
                return error("El pedido no existe.", 404)
            order_status = str(current_order[0]).lower()
            if order_status == "cancelado":
                return error("El pedido fue cancelado y no puede confirmarse.", 409)
            if order_status == "pendiente":
                cursor.execute(
                    "UPDATE pedidos SET estado = 'confirmado' WHERE id_pedido = %s",
                    [order_id],
                )
                order_status = "confirmado"

    return JsonResponse({"estadoPago": "COMPLETED", "estadoPedido": order_status})


@csrf_exempt
def orders_by_filter(request, filter_name, value):
    if request.method != "GET":
        return error("Método no permitido.", 405)
    user = _authenticated_user(request)
    if user is None:
        return error("Debes iniciar sesión para consultar los pedidos.", 401)
    staff = _is_staff(user)
    if filter_name == "usuario":
        try:
            requested_user_id = int(value)
        except ValueError:
            return error("El usuario del pedido no es válido.", 400)
        if not staff and requested_user_id != user["id"]:
            return error("No tienes permiso para consultar los pedidos de otro cliente.", 403)
        result = _all_orders("usuario_id = %s", [requested_user_id])
    elif filter_name == "estado":
        if not staff:
            return error("No tienes permiso para consultar los pedidos de todos los clientes.", 403)
        result = _all_orders("LOWER(estado) = LOWER(%s)", [value])
    else:
        return error("Filtro de pedidos no válido.", 404)
    return JsonResponse(result, safe=False)


@csrf_exempt
def order_detail(request, order_id, action=None, state=None):
    user = _authenticated_user(request)
    if user is None:
        return error("Debes iniciar sesión para acceder a este pedido.", 401)
    staff = _is_staff(user)

    if action == "estado" and request.method == "PUT":
        if not staff:
            return error("No tienes permiso para cambiar el estado de los pedidos.", 403)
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
        try:
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT usuario_id, estado FROM pedidos WHERE id_pedido = %s FOR UPDATE",
                        [order_id],
                    )
                    row = cursor.fetchone()
                    if row is None:
                        return error("El pedido no existe.", 404)
                    if not staff and row[0] != user["id"]:
                        return error("No tienes permiso para cancelar este pedido.", 403)
                    _validate_transition(row[1], "cancelado")
                    cursor.execute(
                        "SELECT producto_id, cantidad, talla FROM detalle_pedidos WHERE pedido_id = %s",
                        [order_id],
                    )
                    for product_id, quantity, size in cursor.fetchall():
                        _adjust_stock(cursor, product_id, size, quantity, restore=True)
                    cursor.execute("UPDATE pedidos SET estado = 'cancelado' WHERE id_pedido = %s", [order_id])
            return JsonResponse(_order_by_id(order_id))
        except ValueError as exc:
            return error(str(exc), 400)

    if action is not None:
        return error("Método no permitido.", 405)
    if request.method == "GET":
        if not staff:
            with connection.cursor() as cursor:
                cursor.execute("SELECT usuario_id FROM pedidos WHERE id_pedido = %s", [order_id])
                row = cursor.fetchone()
            if row is None:
                return error("El pedido no existe.", 404)
            if row[0] != user["id"]:
                return error("No tienes permiso para consultar este pedido.", 403)
        order = _order_by_id(order_id)
        return JsonResponse(order) if order else error("El pedido no existe.", 404)
    if request.method == "DELETE":
        if not staff:
            return error("No tienes permiso para eliminar pedidos.", 403)
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM pedidos WHERE id_pedido = %s", [order_id])
        return JsonResponse({}, status=204)
    if request.method != "PUT":
        return error("Método no permitido.", 405)
    if not staff:
        return error("No tienes permiso para modificar pedidos.", 403)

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
