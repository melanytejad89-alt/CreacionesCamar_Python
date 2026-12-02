import re

from django.contrib.auth.hashers import make_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, connection, transaction
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from .common import error, json_payload, rows_as_dicts


NAME_PATTERN = re.compile(r"[A-Za-zÁÉÍÓÚáéíóúÑñÜü ]{2,100}")
NUIP_PATTERN = re.compile(r"\d{4,15}")
PHONE_PATTERN = re.compile(r"\+?\d{7,15}")
PASSWORD_PATTERN = re.compile(r"^(?=.*[a-z])(?=.*[A-Z])(?=.*\d).{8,}$")

USER_SELECT = """
    SELECT u.id_usuario, u.nombres, u.apellidos, u.nuip, u.email, u.telefono,
           u.activo, u.tipo_documento_id, td.tipo AS tipo_documento,
           COALESCE(r.nombre, 'cliente') AS rol
    FROM usuarios u
    LEFT JOIN tipo_documentos td ON td.id_tipo = u.tipo_documento_id
    LEFT JOIN usuario_roles ur ON ur.usuario_id = u.id_usuario
    LEFT JOIN roles r ON r.id_rol = ur.rol_id
"""


def _serialize_user(row):
    user = {
        "id": row["id_usuario"],
        "idUsuario": f"USR-{row['id_usuario']}",
        "nombres": row["nombres"],
        "apellidos": row["apellidos"],
        "nuip": row["nuip"],
        "email": row["email"],
        "telefono": row["telefono"],
        "rol": row["rol"] or "cliente",
        "activo": bool(row["activo"]),
    }
    if row["tipo_documento_id"] is not None:
        user["tipoDocumento"] = {
            "idTipo": row["tipo_documento_id"],
            "tipo": row["tipo_documento"],
        }
    else:
        user["tipoDocumento"] = None
    return user


def user_by_id(user_id):
    with connection.cursor() as cursor:
        cursor.execute(USER_SELECT + " WHERE u.id_usuario = %s ORDER BY r.id_rol LIMIT 1", [user_id])
        rows = rows_as_dicts(cursor)
    return _serialize_user(rows[0]) if rows else None


def _users(where="", params=None):
    with connection.cursor() as cursor:
        cursor.execute(
            USER_SELECT + (f" WHERE {where}" if where else "") + " ORDER BY u.id_usuario, r.id_rol",
            params or [],
        )
        return [_serialize_user(row) for row in rows_as_dicts(cursor)]


def _validate_profile(payload, current=None, require_password=False):
    current = current or {}
    names = str(payload.get("nombres", current.get("nombres") or "")).strip()
    surnames = str(payload.get("apellidos", current.get("apellidos") or "")).strip()
    nuip = str(payload.get("nuip", current.get("nuip") or "")).strip()
    if current and "nuip" in payload and nuip != str(current.get("nuip") or "").strip():
        raise ValueError("El NUIP no se puede modificar.")
    email = str(payload.get("email", current.get("email") or "")).strip().lower()
    phone = str(payload.get("telefono", current.get("telefono") or "") or "").strip() or None

    if not NAME_PATTERN.fullmatch(names):
        raise ValueError("Los nombres son obligatorios.")
    if not NAME_PATTERN.fullmatch(surnames):
        raise ValueError("Los apellidos son obligatorios.")
    if not NUIP_PATTERN.fullmatch(nuip):
        raise ValueError("El NUIP debe contener solo números y tener entre 4 y 15 dígitos.")
    try:
        validate_email(email)
    except ValidationError:
        raise ValueError("Ingresa un correo válido.")
    if phone and not PHONE_PATTERN.fullmatch(phone):
        raise ValueError("El teléfono debe contener entre 7 y 15 dígitos y puede incluir el prefijo +.")

    password = payload.get("password")
    if require_password or password is not None:
        if not isinstance(password, str) or not PASSWORD_PATTERN.fullmatch(password):
            raise ValueError("La contraseña debe tener mínimo 8 caracteres e incluir mayúscula, minúscula y número.")

    tipo_documento = payload.get("tipoDocumento", current.get("tipoDocumento"))
    if isinstance(tipo_documento, dict):
        tipo_documento = tipo_documento.get("idTipo")
    if tipo_documento in ("", None):
        tipo_documento_id = None
    else:
        try:
            tipo_documento_id = int(tipo_documento)
        except (TypeError, ValueError):
            raise ValueError("El tipo de documento seleccionado no es válido.")
        with connection.cursor() as cursor:
            cursor.execute("SELECT id_tipo FROM tipo_documentos WHERE id_tipo = %s", [tipo_documento_id])
            if cursor.fetchone() is None:
                raise ValueError("El tipo de documento seleccionado no existe.")

    role = str(payload.get("rol", current.get("rol") or "cliente")).strip().lower()
    if role not in {"cliente", "empleado", "admin"}:
        raise ValueError("El rol seleccionado no es válido.")
    return {
        "nombres": names,
        "apellidos": surnames,
        "nuip": nuip,
        "email": email,
        "telefono": phone,
        "password": password,
        "tipo_documento_id": tipo_documento_id,
        "rol": role,
    }


def _store_user(data, user_id=None):
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT id_usuario FROM usuarios WHERE (LOWER(email) = %s OR nuip = %s) AND id_usuario != %s LIMIT 1",
                [data["email"], data["nuip"], user_id or 0],
            )
            if cursor.fetchone():
                raise IntegrityError("El correo o NUIP ya están registrados.")

            if user_id is None:
                cursor.execute(
                    """
                    INSERT INTO usuarios
                        (nombres, apellidos, nuip, email, telefono, password, activo, tipo_documento_id)
                    VALUES (%s, %s, %s, %s, %s, %s, 1, %s)
                    """,
                    [
                        data["nombres"], data["apellidos"], data["nuip"], data["email"],
                        data["telefono"], make_password(data["password"]), data["tipo_documento_id"],
                    ],
                )
                user_id = cursor.lastrowid
            else:
                assignments = [
                    "nombres = %s", "apellidos = %s", "nuip = %s", "email = %s",
                    "telefono = %s", "tipo_documento_id = %s",
                ]
                values = [
                    data["nombres"], data["apellidos"], data["nuip"], data["email"],
                    data["telefono"], data["tipo_documento_id"],
                ]
                if data["password"] is not None:
                    assignments.append("password = %s")
                    values.append(make_password(data["password"]))
                cursor.execute(
                    f"UPDATE usuarios SET {', '.join(assignments)} WHERE id_usuario = %s",
                    [*values, user_id],
                )
                if cursor.rowcount == 0:
                    cursor.execute("SELECT id_usuario FROM usuarios WHERE id_usuario = %s", [user_id])
                    if cursor.fetchone() is None:
                        return None

            cursor.execute("SELECT id_rol FROM roles WHERE nombre = %s", [data["rol"]])
            role = cursor.fetchone()
            if role is None:
                raise ValueError("El rol seleccionado no existe en la base de datos.")
            cursor.execute("DELETE FROM usuario_roles WHERE usuario_id = %s", [user_id])
            cursor.execute(
                "INSERT INTO usuario_roles (usuario_id, rol_id) VALUES (%s, %s)",
                [user_id, role[0]],
            )
    return user_id


@csrf_exempt
def user_collection(request):
    if request.method == "GET":
        return JsonResponse(_users(), safe=False)
    if request.method != "POST":
        return error("Método no permitido.", 405)
    payload = json_payload(request)
    if payload is None:
        return error("El cuerpo de la solicitud debe ser JSON válido.", 400)
    try:
        data = _validate_profile(payload, require_password=True)
        if data["tipo_documento_id"] is None:
            raise ValueError("El tipo de documento seleccionado no es válido.")
        user_id = _store_user(data)
        return JsonResponse(user_by_id(user_id), status=201)
    except ValueError as exc:
        return error(str(exc), 400)
    except IntegrityError:
        return error("El correo o NUIP ya están registrados.", 409)


@csrf_exempt
def users_by_filter(request, filter_name, value=None):
    if request.method != "GET":
        return error("Método no permitido.", 405)
    if filter_name == "activos":
        result = _users("u.activo = 1")
    elif filter_name == "inactivos":
        result = _users("u.activo = 0")
    elif filter_name == "rol":
        result = _users("LOWER(r.nombre) = LOWER(%s)", [value])
    elif filter_name == "email":
        result = _users("LOWER(u.email) = LOWER(%s)", [value])
    else:
        return error("Filtro de usuarios no válido.", 404)
    return JsonResponse(result, safe=False) if filter_name != "email" else (
        JsonResponse(result[0]) if result else error("El usuario no existe.", 404)
    )


@csrf_exempt
def user_detail(request, user_id, action=None):
    if action in {"activar", "desactivar"} and request.method == "PUT":
        with connection.cursor() as cursor:
            cursor.execute("UPDATE usuarios SET activo = %s WHERE id_usuario = %s", [action == "activar", user_id])
        return JsonResponse({}, status=200)

    if request.method == "GET":
        user = user_by_id(user_id)
        return JsonResponse(user) if user else error("El usuario no existe.", 404)
    if request.method == "DELETE":
        with connection.cursor() as cursor:
            cursor.execute("UPDATE usuarios SET activo = 0 WHERE id_usuario = %s", [user_id])
        return JsonResponse({}, status=204) if cursor.rowcount else error("El usuario no existe.", 404)
    if request.method != "PUT":
        return error("Método no permitido.", 405)

    payload = json_payload(request)
    if payload is None:
        return error("El cuerpo de la solicitud debe ser JSON válido.", 400)
    current = user_by_id(user_id)
    if current is None:
        return error("El usuario no existe.", 404)
    try:
        data = _validate_profile(payload, current)
        saved_id = _store_user(data, user_id)
        return JsonResponse(user_by_id(saved_id)) if saved_id else error("El usuario no existe.", 404)
    except ValueError as exc:
        return error(str(exc), 400)
    except IntegrityError:
        return error("El correo o NUIP ya están registrados.", 409)
