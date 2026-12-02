import json

from django.db import connection
from django.test import TestCase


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
            cursor.execute("INSERT INTO roles (id_rol, nombre) VALUES (3, 'cliente')")
            cursor.execute("INSERT INTO tipo_documentos (id_tipo, tipo) VALUES (1, 'Cédula')")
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

