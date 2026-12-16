import json
from base64 import urlsafe_b64decode
from datetime import timedelta
from email import message_from_bytes
from email.policy import default
from unittest.mock import patch

from django.db import connection
from django.core.mail import EmailMessage
from django.test import TestCase, override_settings
from django.utils import timezone

from accounts.email_backends import (
    GmailOAuth2EmailBackend,
    GmailOAuth2EmailError,
    GMAIL_SEND_SCOPE,
    GMAIL_SEND_URL,
)


class AuthenticationApiTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with connection.cursor() as cursor:
            cursor.execute(
                """
                CREATE TABLE usuarios (
                    id_usuario INTEGER PRIMARY KEY AUTOINCREMENT,
                    nombres VARCHAR(100) NOT NULL,
                    apellidos VARCHAR(100) NOT NULL,
                    nuip VARCHAR(15) NOT NULL UNIQUE,
                    email VARCHAR(150) NOT NULL UNIQUE,
                    telefono VARCHAR(20),
                    password VARCHAR(255) NOT NULL,
                    activo INTEGER NOT NULL DEFAULT 1,
                    tipo_documento_id INTEGER
                )
                """
            )
            cursor.execute("CREATE TABLE roles (id_rol INTEGER PRIMARY KEY, nombre VARCHAR(50) UNIQUE)")
            cursor.execute("CREATE TABLE usuario_roles (usuario_id INTEGER, rol_id INTEGER)")
            cursor.execute(
                "CREATE TABLE tipo_documentos (id_tipo INTEGER PRIMARY KEY, tipo VARCHAR(50) NOT NULL)"
            )
            cursor.execute(
                """
                CREATE TABLE password_reset_tokens (
                    token_hash CHAR(64) PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    expires_at DATETIME NOT NULL,
                    used_at DATETIME NULL,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            cursor.execute("INSERT INTO roles (id_rol, nombre) VALUES (3, 'cliente')")
            cursor.execute(
                "INSERT INTO roles (id_rol, nombre) VALUES (1, 'admin'), (2, 'empleado')"
            )
            cursor.execute("INSERT INTO tipo_documentos (id_tipo, tipo) VALUES (1, 'Cédula')")
            cursor.execute("INSERT INTO tipo_documentos (id_tipo, tipo) VALUES (2, 'Cédula de extranjería')")
            cursor.execute("INSERT INTO tipo_documentos (id_tipo, tipo) VALUES (3, 'Pasaporte')")
            cursor.execute(
                """
                INSERT INTO usuarios
                    (nombres, apellidos, nuip, email, password, activo, tipo_documento_id)
                VALUES ('Cliente', 'Anterior', '1000000000', 'anterior@example.com', 'Legacy123', 1, 1)
                """
            )
            cursor.execute(
                "INSERT INTO usuario_roles (usuario_id, rol_id) VALUES (1, 3)"
            )

    def post_json(self, view, payload):
        return self.client.post(
            f"/api/auth/{view}/",
            data=json.dumps(payload),
            content_type="application/json",
        )

    def test_register_creates_customer_with_hashed_password(self):
        response = self.post_json(
            "register",
            {
                "nombres": "Ana María",
                "apellidos": "Pérez",
                "nuip": "123456789",
                "email": "ana@example.com",
                "tipoDocumento": {"idTipo": 1},
                "password": "Clave123",
            },
        )

        self.assertEqual(response.status_code, 201)
        body = json.loads(response.content)
        self.assertEqual(body["user"]["rol"], "cliente")
        self.assertNotIn("password", body["user"])
        with connection.cursor() as cursor:
            cursor.execute("SELECT password FROM usuarios WHERE email = %s", ["ana@example.com"])
            stored_password = cursor.fetchone()[0]
        self.assertTrue(stored_password.startswith("pbkdf2_sha256$"))

    def test_register_accepts_alphanumeric_passport(self):
        response = self.post_json(
            "register",
            {
                "nombres": "Carlos",
                "apellidos": "Ruiz",
                "nuip": "AB123456",
                "email": "pasaporte@example.com",
                "tipoDocumento": {"idTipo": 3},
                "password": "Clave123",
            },
        )

        self.assertEqual(response.status_code, 201)

    def test_register_accepts_alphanumeric_foreign_cedula(self):
        response = self.post_json(
            "register",
            {
                "nombres": "Camila",
                "apellidos": "Torres",
                "nuip": "EX123456",
                "email": "extranjera@example.com",
                "tipoDocumento": {"idTipo": 2},
                "password": "Clave123",
            },
        )

        self.assertEqual(response.status_code, 201)
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT nuip, tipo_documento_id FROM usuarios WHERE email = %s",
                ["extranjera@example.com"],
            )
            stored_document = cursor.fetchone()
        self.assertEqual(stored_document, ("EX123456", 2))

    def test_register_rejects_letters_for_numeric_document(self):
        response = self.post_json(
            "register",
            {
                "nombres": "Carlos",
                "apellidos": "Ruiz",
                "nuip": "AB123456",
                "email": "cedula@example.com",
                "tipoDocumento": {"idTipo": 1},
                "password": "Clave123",
            },
        )

        self.assertEqual(response.status_code, 400)

    def test_login_upgrades_legacy_password_and_returns_token(self):
        response = self.post_json("login", {"email": "anterior@example.com", "password": "Legacy123"})

        self.assertEqual(response.status_code, 200)
        body = json.loads(response.content)
        self.assertTrue(body["token"])
        self.assertEqual(body["user"]["id"], 1)
        with connection.cursor() as cursor:
            cursor.execute("SELECT password FROM usuarios WHERE id_usuario = 1")
            stored_password = cursor.fetchone()[0]
        self.assertTrue(stored_password.startswith("pbkdf2_sha256$"))

    def test_register_rejects_duplicate_email(self):
        response = self.post_json(
            "register",
            {
                "nombres": "Ana María",
                "apellidos": "Pérez",
                "nuip": "123456789",
                "email": "anterior@example.com",
                "password": "Clave123",
            },
        )

        self.assertEqual(response.status_code, 409)

    def test_login_token_can_be_checked_by_me_endpoint(self):
        login_response = self.post_json("login", {"email": "anterior@example.com", "password": "Legacy123"})
        token = json.loads(login_response.content)["token"]

        response = self.client.get(
            "/api/auth/me/",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.content)["user"]["email"], "anterior@example.com")

    def test_login_rejects_an_incorrect_password(self):
        response = self.post_json("login", {"email": "anterior@example.com", "password": "Wrong123"})

        self.assertEqual(response.status_code, 401)

    def test_preflight_allows_the_vite_development_origin(self):
        response = self.client.options(
            "/api/auth/login/",
            HTTP_ORIGIN="http://localhost:5173",
        )

        self.assertEqual(response.status_code, 204)
        self.assertEqual(response["Access-Control-Allow-Origin"], "http://localhost:5173")
        self.assertIn("POST", response["Access-Control-Allow-Methods"])
        self.assertIn("DELETE", response["Access-Control-Allow-Methods"])

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        FRONTEND_URL="http://localhost:5173",
    )
    def test_password_reset_email_uses_a_hashed_single_use_token_and_updates_password(self):
        from django.core import mail
        from urllib.parse import parse_qs, urlparse

        request_response = self.post_json(
            "password-reset/request",
            {"email": "anterior@example.com"},
        )

        self.assertEqual(request_response.status_code, 200)
        self.assertNotIn("token", json.loads(request_response.content))
        self.assertEqual(len(mail.outbox), 1)
        reset_url = next(
            line for line in mail.outbox[0].body.splitlines() if line.startswith("http")
        )
        token = parse_qs(urlparse(reset_url).query)["token"][0]
        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE usuario_roles SET rol_id = 2 WHERE usuario_id = 1"
            )
            cursor.execute(
                "SELECT token_hash, used_at FROM password_reset_tokens WHERE user_id = 1"
            )
            token_hash, used_at = cursor.fetchone()
        self.assertNotEqual(token_hash, token)
        self.assertIsNone(used_at)

        reset_response = self.post_json(
            "password-reset/confirm",
            {
                "token": token,
                "password": "NuevaClave123",
                "confirmPassword": "NuevaClave123",
            },
        )

        self.assertEqual(reset_response.status_code, 200)
        with connection.cursor() as cursor:
            cursor.execute("SELECT password FROM usuarios WHERE id_usuario = 1")
            stored_password = cursor.fetchone()[0]
            cursor.execute(
                "SELECT used_at FROM password_reset_tokens WHERE token_hash = %s",
                [token_hash],
            )
            self.assertIsNotNone(cursor.fetchone()[0])
        self.assertTrue(stored_password.startswith("pbkdf2_sha256$"))
        with connection.cursor() as cursor:
            cursor.execute("SELECT rol_id FROM usuario_roles WHERE usuario_id = 1")
            self.assertEqual(cursor.fetchone()[0], 2)
        self.assertEqual(
            self.post_json(
                "login",
                {"email": "anterior@example.com", "password": "NuevaClave123"},
            ).status_code,
            200,
        )
        self.assertEqual(
            self.post_json(
                "password-reset/confirm",
                {
                    "token": token,
                    "password": "OtraClave123",
                    "confirmPassword": "OtraClave123",
                },
            ).status_code,
            400,
        )

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        FRONTEND_URL="http://localhost:5173",
    )
    def test_password_reset_rejects_an_expired_token(self):
        from django.core import mail
        from urllib.parse import parse_qs, urlparse

        self.post_json("password-reset/request", {"email": "anterior@example.com"})
        reset_url = next(
            line for line in mail.outbox[0].body.splitlines() if line.startswith("http")
        )
        token = parse_qs(urlparse(reset_url).query)["token"][0]
        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE password_reset_tokens SET expires_at = %s WHERE user_id = 1",
                [timezone.now() - timedelta(seconds=1)],
            )

        response = self.post_json(
            "password-reset/confirm",
            {
                "token": token,
                "password": "NuevaClave123",
                "confirmPassword": "NuevaClave123",
            },
        )

        self.assertEqual(response.status_code, 400)
        with connection.cursor() as cursor:
            cursor.execute("SELECT password FROM usuarios WHERE id_usuario = 1")
            self.assertEqual(cursor.fetchone()[0], "Legacy123")

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_password_reset_request_does_not_disclose_unknown_email(self):
        from django.core import mail

        known_response = self.post_json(
            "password-reset/request",
            {"email": "anterior@example.com"},
        )
        unknown_response = self.post_json(
            "password-reset/request",
            {"email": "nadie@example.com"},
        )

        self.assertEqual(known_response.status_code, unknown_response.status_code)
        self.assertEqual(
            json.loads(known_response.content)["message"],
            json.loads(unknown_response.content)["message"],
        )
        self.assertEqual(len(mail.outbox), 1)

    def test_password_reset_reports_mail_delivery_failure_and_discards_token(self):
        with self.assertLogs("accounts.views", level="ERROR"):
            with patch(
                "accounts.views.send_mail",
                side_effect=GmailOAuth2EmailError("OAuth rejected."),
            ):
                response = self.post_json(
                    "password-reset/request",
                    {"email": "anterior@example.com"},
                )

        self.assertEqual(response.status_code, 503)
        with connection.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM password_reset_tokens")
            self.assertEqual(cursor.fetchone()[0], 0)

    def test_password_reset_rejects_mismatched_confirmation_without_changing_password(self):
        response = self.post_json(
            "password-reset/confirm",
            {
                "token": "not-a-valid-token",
                "password": "NuevaClave123",
                "confirmPassword": "OtraClave123",
            },
        )

        self.assertEqual(response.status_code, 400)
        with connection.cursor() as cursor:
            cursor.execute("SELECT password FROM usuarios WHERE id_usuario = 1")
            self.assertEqual(cursor.fetchone()[0], "Legacy123")


class GmailOAuth2EmailBackendTests(TestCase):
    @override_settings(
        GMAIL_OAUTH_CLIENT_ID="",
        GMAIL_OAUTH_CLIENT_SECRET="",
        GMAIL_OAUTH_REFRESH_TOKEN="",
    )
    def test_requires_oauth_credentials_before_sending(self):
        message = EmailMessage(
            "Recovery subject",
            "Recovery body",
            "creacionescamar@gmail.com",
            ["customer@example.com"],
        )

        with self.assertRaises(GmailOAuth2EmailError):
            GmailOAuth2EmailBackend().send_messages([message])

    @override_settings(
        GMAIL_OAUTH_CLIENT_ID="client-id",
        GMAIL_OAUTH_CLIENT_SECRET="client-secret",
        GMAIL_OAUTH_REFRESH_TOKEN="refresh-token",
        GMAIL_SENDER_EMAIL="creacionescamar@gmail.com",
        DEFAULT_FROM_EMAIL="creacionescamar@gmail.com",
        GMAIL_API_TIMEOUT=12,
    )
    @patch("accounts.email_backends.AuthorizedSession")
    @patch("accounts.email_backends.Request")
    @patch("accounts.email_backends.Credentials")
    def test_refreshes_oauth_credentials_and_sends_mime_message(
        self,
        credentials_factory,
        request_factory,
        session_factory,
    ):
        session = session_factory.return_value.__enter__.return_value
        message = EmailMessage(
            "Recovery subject",
            "Recovery body",
            "creacionescamar@gmail.com",
            ["customer@example.com"],
        )

        sent = GmailOAuth2EmailBackend().send_messages([message])

        self.assertEqual(sent, 1)
        credentials_factory.assert_called_once_with(
            token=None,
            refresh_token="refresh-token",
            token_uri="https://oauth2.googleapis.com/token",
            client_id="client-id",
            client_secret="client-secret",
            scopes=[GMAIL_SEND_SCOPE],
        )
        credentials_factory.return_value.refresh.assert_called_once()
        request_factory.assert_called_once_with()
        refresh_request = credentials_factory.return_value.refresh.call_args.args[0]
        self.assertIs(refresh_request.func, request_factory.return_value)
        self.assertEqual(refresh_request.keywords, {"timeout": 12})
        refresh_request("https://oauth2.googleapis.com/token", method="POST", body="grant")
        request_factory.return_value.assert_called_once_with(
            "https://oauth2.googleapis.com/token",
            method="POST",
            body="grant",
            timeout=12,
        )
        session.post.assert_called_once()
        args, kwargs = session.post.call_args
        self.assertEqual(args[0], GMAIL_SEND_URL)
        self.assertEqual(kwargs["timeout"], 12)
        raw_message = kwargs["json"]["raw"]
        decoded = urlsafe_b64decode(raw_message + "=" * (-len(raw_message) % 4))
        parsed_message = message_from_bytes(decoded, policy=default)
        self.assertEqual(parsed_message["Subject"], "Recovery subject")
        self.assertEqual(parsed_message["To"], "customer@example.com")
        session.post.return_value.raise_for_status.assert_called_once()

