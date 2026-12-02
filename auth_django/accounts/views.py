import json
import logging
import re

from django.conf import settings
from django.contrib.auth.hashers import check_password, identify_hasher, make_password
from django.core import signing
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.http import JsonResponse
from django.utils.crypto import constant_time_compare
from django.views.decorators.csrf import csrf_exempt


TOKEN_SALT = "creaciones-camar.auth"
NAME_PATTERN = re.compile(r"[A-Za-zÁÉÍÓÚáéíóúÑñÜü ]{2,100}")
NUIP_PATTERN = re.compile(r"\d{4,15}")
PHONE_PATTERN = re.compile(r"\+?\d{7,15}")
PASSWORD_PATTERN = re.compile(r"^(?=.*[a-z])(?=.*[A-Z])(?=.*\d).{8,}$")
logger = logging.getLogger(__name__)


class MissingCustomerRoleError(Exception):
    pass


def _json_payload(request):
    try:
        payload = json.loads(request.body or b"{}")
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _error(message, status):
    return JsonResponse({"message": message}, status=status)


def _user_payload(row):
    return {
        "id": row[0],
        "idUsuario": row[0],
        "nombres": row[1],
        "apellidos": row[2],
        "nuip": row[3],
        "email": row[4],
        "telefono": row[5],
        "rol": row[6] or "cliente",
        "activo": bool(row[7]),
    }


def _get_user_by_id(user_id):
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT u.id_usuario, u.nombres, u.apellidos, u.nuip, u.email,
                   u.telefono, COALESCE(r.nombre, 'cliente'), u.activo
            FROM usuarios u
            LEFT JOIN usuario_roles ur ON ur.usuario_id = u.id_usuario
            LEFT JOIN roles r ON r.id_rol = ur.rol_id
            WHERE u.id_usuario = %s
            ORDER BY r.id_rol
            LIMIT 1
            """,
            [user_id],
        )
        return cursor.fetchone()


def _password_matches(raw_password, encoded_password):
    if not isinstance(encoded_password, str) or not encoded_password:
        return False, False
    try:
        hasher = identify_hasher(encoded_password)
    except (TypeError, ValueError):
        return constant_time_compare(raw_password, encoded_password), True

    try:
        return check_password(raw_password, encoded_password), hasher.must_update(encoded_password)
    except (TypeError, ValueError):
        return False, False


def _valid_password(password):
    return isinstance(password, str) and PASSWORD_PATTERN.fullmatch(password)


@csrf_exempt
def health(request):
    if request.method != "GET":
        return _error("Método no permitido.", 405)
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except DatabaseError:
        logger.exception("Django could not connect to the configured MySQL-compatible database.")
        return _error("No se pudo conectar con la base de datos configurada.", 503)
    return JsonResponse({"status": "ok"})


@csrf_exempt
def register(request):
    if request.method != "POST":
        return _error("Método no permitido.", 405)

    payload = _json_payload(request)
    if payload is None:
        return _error("El cuerpo de la solicitud debe ser JSON válido.", 400)

    nombres = str(payload.get("nombres", payload.get("p_nom_usuario", ""))).strip()
    apellidos = str(payload.get("apellidos", payload.get("p_ape_usuario", ""))).strip()
    nuip = str(payload.get("nuip", payload.get("documento", ""))).strip()
    email = str(payload.get("email", payload.get("correo", ""))).strip().lower()
    telefono = str(payload.get("telefono") or "").strip() or None
    password = payload.get("password")

    if not NAME_PATTERN.fullmatch(nombres) or not NAME_PATTERN.fullmatch(apellidos):
        return _error("Ingresa nombres y apellidos válidos (2 a 100 letras).", 400)
    if not NUIP_PATTERN.fullmatch(nuip):
        return _error("El NUIP debe contener solo números y tener entre 4 y 15 dígitos.", 400)
    try:
        validate_email(email)
    except ValidationError:
        return _error("Ingresa un correo válido.", 400)
    if telefono and not PHONE_PATTERN.fullmatch(telefono):
        return _error("El teléfono debe contener entre 7 y 15 dígitos y puede incluir el prefijo +.", 400)
    if not _valid_password(password):
        return _error("La contraseña debe tener mínimo 8 caracteres e incluir mayúscula, minúscula y número.", 400)

    tipo_documento = payload.get("tipoDocumento")
    if isinstance(tipo_documento, dict):
        tipo_documento = tipo_documento.get("idTipo")
    try:
        tipo_documento_id = int(tipo_documento) if tipo_documento not in (None, "") else None
        if tipo_documento_id is not None and tipo_documento_id < 1:
            raise ValueError
    except (TypeError, ValueError):
        return _error("El tipo de documento seleccionado no es válido.", 400)

    try:
        with transaction.atomic():
            with connection.cursor() as cursor:
                if tipo_documento_id is not None:
                    cursor.execute(
                        "SELECT id_tipo FROM tipo_documentos WHERE id_tipo = %s",
                        [tipo_documento_id],
                    )
                    if cursor.fetchone() is None:
                        return _error("El tipo de documento seleccionado no existe.", 400)

                    #

                cursor.execute(
                    """
                    INSERT INTO usuarios
                        (nombres, apellidos, nuip, email, telefono, password, activo, tipo_documento_id)
                    VALUES (%s, %s, %s, %s, %s, %s, 1, %s)
                    """,
                    [nombres, apellidos, nuip, email, telefono, make_password(password), tipo_documento_id],
                )
                user_id = cursor.lastrowid
                cursor.execute("SELECT id_rol FROM roles WHERE nombre = %s", ["cliente"])
                role = cursor.fetchone()
                if role is None:
                    raise MissingCustomerRoleError
                cursor.execute(
                    "INSERT INTO usuario_roles (usuario_id, rol_id) VALUES (%s, %s)",
                    [user_id, role[0]],
                )

#

    except IntegrityError:
        return _error("El correo o NUIP ya están registrados.", 409)
    except MissingCustomerRoleError:
        return _error("Falta configurar el rol cliente en la base de datos.", 503)

    user = _user_payload(_get_user_by_id(user_id))
    token = signing.dumps({"id": user["id"]}, salt=TOKEN_SALT, compress=True)
    return JsonResponse({"user": user, "token": token}, status=201)


@csrf_exempt
def login(request):
    if request.method != "POST":
        return _error("Método no permitido.", 405)

    payload = _json_payload(request)
    if payload is None:
        return _error("El cuerpo de la solicitud debe ser JSON válido.", 400)
    email = str(payload.get("email", payload.get("correo", ""))).strip().lower()
    password = payload.get("password", payload.get("contraseña"))
    if not email or not isinstance(password, str) or not password:
        return _error("Correo o contraseña incorrectos.", 400)

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT u.id_usuario, u.password, u.activo
            FROM usuarios u
            WHERE LOWER(u.email) = %s
            LIMIT 1
            """,
            [email],
        )
        row = cursor.fetchone()

    if row is None or not row[2]:
        return _error("Credenciales inválidas.", 401)

    matches, upgrade_password = _password_matches(password, row[1])
    if not matches:
        
        return _error("Credenciales inválidas.", 401)
    if upgrade_password:
        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE usuarios SET password = %s WHERE id_usuario = %s",
                [make_password(password), row[0]],
            )
            

    user = _user_payload(_get_user_by_id(row[0]))
    token = signing.dumps({"id": user["id"]}, salt=TOKEN_SALT, compress=True)
    return JsonResponse({"user": user, "token": token})


@csrf_exempt
def me(request):
    if request.method != "GET":
        return _error("Método no permitido.", 405)
    scheme, separator, token = request.headers.get("Authorization", "").partition(" ")
    if not separator or scheme.lower() != "bearer" or not token:
        return _error("La sesión no es válida o expiró.", 401)
    try:
        data = signing.loads(token, salt=TOKEN_SALT, max_age=settings.AUTH_TOKEN_MAX_AGE)
    except signing.BadSignature:
        return _error("La sesión no es válida o expiró.", 401)

    if not isinstance(data, dict):
        return _error("La sesión no es válida o expiró.", 401)
    user = _get_user_by_id(data.get("id"))
    if user is None or not user[7]:
        return _error("La sesión no es válida o expiró.", 401)
    return JsonResponse({"user": _user_payload(user)})


