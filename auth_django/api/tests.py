from io import BytesIO
import json
from decimal import Decimal
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core import signing
from django.db import IntegrityError
from django.test import TestCase, override_settings
from openpyxl import Workbook, load_workbook

from accounts.views import TOKEN_SALT
from .orders import _create_order, _positive_integer, _validate_delivery_fields
from .users import _resolve_document_type, _validate_profile


def create_user_workbook(rows):
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(("Nombres", "Apellidos", "NUIP", "Email", "Telefono", "TipoDocumento", "Rol", "Password"))
    for row in rows:
        sheet.append(row)
    output = BytesIO()
    workbook.save(output)
    return SimpleUploadedFile(
        "usuarios.xlsx",
        output.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


def authorization_headers(user_id):
    token = signing.dumps({"id": user_id}, salt=TOKEN_SALT, compress=True)
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}


class ProductCategoryApiTests(TestCase):
    @patch("api.catalog._products")
    def test_products_by_category_passes_category_id_to_query(self, products):
        products.return_value = []

        response = self.client.get("/api/productos/categoria/12")

        self.assertEqual(response.status_code, 200)
        products.assert_called_once_with("p.categoria_id = %s", [12])


class UserProfileValidationTests(TestCase):
    def test_existing_user_nuip_cannot_be_changed(self):
        current = {
            "nombres": "Ana",
            "apellidos": "Pérez",
            "nuip": "12345678",
            "email": "ana@example.com",
            "rol": "cliente",
        }

        with self.assertRaisesRegex(ValueError, "El NUIP no se puede modificar"):
            _validate_profile({"nuip": "87654321"}, current)


class OrderInputValidationTests(TestCase):
    @patch("api.orders.user_by_id", return_value={"activo": True, "telefono": ""})
    def test_order_requires_a_phone_saved_in_the_user_profile(self, user_by_id):
        with self.assertRaisesRegex(ValueError, "Actualízalo desde tu perfil"):
            _create_order({"usuarioId": 12, "telefono": "3001234567"})

        user_by_id.assert_called_once_with(12)

    def test_quantity_must_be_a_positive_integer_without_truncating_decimals(self):
        self.assertEqual(_positive_integer(3, "Cantidad inválida"), 3)
        for value in (0, -1, 1.5, True, "2.5"):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "Cantidad inválida"):
                _positive_integer(value, "Cantidad inválida")

    def test_order_delivery_address_must_fit_the_database_field(self):
        payload = {
            "pais": "Colombia",
            "ciudad": "Bogotá",
            "direccion": "A" * 256,
        }

        with self.assertRaisesRegex(ValueError, "máximo 255 caracteres"):
            _validate_delivery_fields(payload)

    def test_order_delivery_validation_returns_a_clear_required_field_message(self):
        payload = {
            "pais": "Colombia",
            "ciudad": "",
            "direccion": "Calle 10 # 12-34",
        }

        with self.assertRaisesRegex(ValueError, "Selecciona una ciudad para la entrega"):
            _validate_delivery_fields(payload)


class OrderOwnershipApiTests(TestCase):
    @patch("api.orders.user_by_id", return_value={"id": 1, "activo": True, "rol": "cliente"})
    @patch("api.orders._all_orders")
    def test_customer_cannot_list_another_customers_orders(self, all_orders, user_by_id):
        response = self.client.get("/api/pedidos/usuario/2", **authorization_headers(1))

        self.assertEqual(response.status_code, 403)
        all_orders.assert_not_called()

    @patch("api.orders.user_by_id", return_value={"id": 1, "activo": True, "rol": "cliente"})
    @patch("api.orders._all_orders", return_value=[])
    def test_customer_order_list_is_filtered_to_authenticated_user(self, all_orders, user_by_id):
        response = self.client.get("/api/pedidos/usuario/1", **authorization_headers(1))

        self.assertEqual(response.status_code, 200)
        all_orders.assert_called_once_with("usuario_id = %s", [1])

    @patch("api.orders.user_by_id", return_value={"id": 1, "activo": True, "rol": "cliente"})
    @patch("api.orders._all_orders")
    def test_customer_cannot_access_unfiltered_order_list(self, all_orders, user_by_id):
        response = self.client.get("/api/pedidos", **authorization_headers(1))

        self.assertEqual(response.status_code, 403)
        all_orders.assert_not_called()

    @patch("api.orders.user_by_id", return_value={"id": 1, "activo": True, "rol": "cliente"})
    @patch("api.orders._create_order", return_value=42)
    @patch("api.orders._order_by_id", return_value={"id": 42})
    def test_order_creation_uses_authenticated_user_instead_of_payload_user(
        self, order_by_id, create_order, user_by_id
    ):
        response = self.client.post(
            "/api/pedidos",
            data=json.dumps({"usuario": {"id": 2}, "usuarioId": 2}),
            content_type="application/json",
            **authorization_headers(1),
        )

        self.assertEqual(response.status_code, 201)
        payload = create_order.call_args.args[0]
        self.assertEqual(payload["usuario"], {"id": 1})
        self.assertNotIn("usuarioId", payload)

    @patch("api.orders.user_by_id", return_value={"id": 1, "activo": True, "rol": "cliente"})
    @patch("api.orders.connection.cursor")
    def test_customer_cannot_cancel_another_customers_order(self, cursor_factory, user_by_id):
        cursor = cursor_factory.return_value.__enter__.return_value
        cursor.fetchone.return_value = (2, "pendiente")

        response = self.client.put(
            "/api/pedidos/42/cancelar",
            data="",
            content_type="application/json",
            **authorization_headers(1),
        )

        self.assertEqual(response.status_code, 403)
        executed_queries = [call.args[0] for call in cursor.execute.call_args_list]
        self.assertIn("SELECT usuario_id, estado FROM pedidos WHERE id_pedido = %s FOR UPDATE", executed_queries)
        self.assertFalse(any(query.startswith("SELECT producto_id") for query in executed_queries))

    @patch("api.orders.user_by_id", return_value={"id": 1, "activo": True, "rol": "cliente"})
    @patch("api.orders.connection.cursor")
    @patch("api.orders._order_by_id")
    def test_customer_cannot_read_another_customers_order(
        self, order_by_id, cursor_factory, user_by_id
    ):
        cursor = cursor_factory.return_value.__enter__.return_value
        cursor.fetchone.return_value = (2,)

        response = self.client.get("/api/pedidos/42", **authorization_headers(1))

        self.assertEqual(response.status_code, 403)
        order_by_id.assert_not_called()

    @patch("api.orders.user_by_id", return_value={"id": 7, "activo": True, "rol": "admin"})
    @patch("api.orders._all_orders", return_value=[])
    def test_staff_can_access_all_orders(self, all_orders, user_by_id):
        response = self.client.get("/api/pedidos", **authorization_headers(7))

        self.assertEqual(response.status_code, 200)
        all_orders.assert_called_once_with()


class PayPalPaymentApiTests(TestCase):
    @override_settings(
        PAYPAL_CLIENT_ID="sandbox-client",
        PAYPAL_CLIENT_SECRET="sandbox-secret",
        PAYPAL_API_URL="https://api-m.sandbox.paypal.com",
        PAYPAL_RETURN_URL="http://localhost:5173/cliente/checkout",
    )
    @patch("api.orders._authenticated_user", return_value={"id": 7, "activo": True, "rol": "cliente"})
    @patch("api.orders._create_order", return_value=42)
    @patch("api.orders._order_by_id", return_value={"id": 42, "total": Decimal("12000.00")})
    @patch(
        "api.orders._paypal_api_request",
        return_value={
            "id": "PAY-42",
            "status": "CREATED",
            "links": [{"rel": "approve", "href": "https://www.sandbox.paypal.com/checkoutnow?token=PAY-42"}],
        },
    )
    def test_start_payment_uses_server_order_total_and_signed_reference(
        self, paypal_api_request, order_by_id, create_order, authenticated_user
    ):
        response = self.client.post(
            "/api/pagos/paypal/iniciar",
            data=json.dumps(
                {
                    "usuarioId": 99,
                    "total": 1,
                    "pais": "Colombia",
                    "ciudad": "Bogotá",
                    "direccion": "Calle 10",
                    "detalles": [{"producto": {"id": 1}, "cantidad": 1, "talla": "M"}],
                }
            ),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 201)
        body = json.loads(response.content)
        self.assertEqual(body["pedidoId"], 42)
        self.assertEqual(body["approvalUrl"], "https://www.sandbox.paypal.com/checkoutnow?token=PAY-42")
        payload = create_order.call_args.args[0]
        self.assertEqual(payload["usuario"], {"id": 7})
        self.assertEqual(payload["metodoPagoNombre"], "PayPal")
        self.assertNotIn("usuarioId", payload)
        paypal_body = paypal_api_request.call_args.args[1]
        self.assertEqual(paypal_body["purchase_units"][0]["reference_id"], "CC-42")
        self.assertEqual(paypal_body["purchase_units"][0]["amount"], {"currency_code": "COP", "value": "12000.00"})
        self.assertEqual(
            paypal_body["application_context"]["return_url"],
            "http://localhost:5173/cliente/checkout?pedido=42",
        )
        order_by_id.assert_called_once_with(42)
        authenticated_user.assert_called_once()

    @override_settings(
        PAYPAL_CLIENT_ID="",
        PAYPAL_CLIENT_SECRET="",
        PAYPAL_API_URL="https://api-m.sandbox.paypal.com",
    )
    @patch("api.orders._authenticated_user", return_value={"id": 7, "activo": True, "rol": "cliente"})
    @patch("api.orders._create_order")
    def test_start_payment_does_not_create_order_without_sandbox_credentials(
        self, create_order, authenticated_user
    ):
        response = self.client.post(
            "/api/pagos/paypal/iniciar",
            data=json.dumps({"detalles": []}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 503)
        create_order.assert_not_called()
        authenticated_user.assert_called_once()

    @override_settings(
        PAYPAL_CLIENT_ID="sandbox-client",
        PAYPAL_CLIENT_SECRET="sandbox-secret",
        PAYPAL_API_URL="https://api-m.sandbox.paypal.com",
    )
    @patch("api.orders._authenticated_user", return_value={"id": 7, "activo": True, "rol": "cliente"})
    @patch(
        "api.orders._paypal_api_request",
        side_effect=[
            {
                "id": "PAY-42",
                "status": "APPROVED",
                "purchase_units": [
                    {
                        "reference_id": "CC-42",
                        "custom_id": "42",
                        "amount": {"value": "12000.00", "currency_code": "COP"},
                    }
                ],
            },
            {
                "id": "PAY-42",
                "status": "COMPLETED",
                "purchase_units": [
                    {
                        "reference_id": "CC-42",
                        "custom_id": "42",
                        "payments": {
                            "captures": [
                                {
                                    "status": "COMPLETED",
                                    "amount": {"value": "12000.00", "currency_code": "COP"},
                                }
                            ]
                        },
                    }
                ],
            },
        ],
    )
    @patch("api.orders.connection.cursor")
    def test_completed_paypal_capture_confirms_the_matching_order(
        self, cursor_factory, paypal_api_request, authenticated_user
    ):
        cursor = cursor_factory.return_value.__enter__.return_value
        cursor.fetchone.side_effect = [
            (7, Decimal("12000.00"), "pendiente", "PayPal"),
            ("pendiente",),
        ]

        response = self.client.post(
            "/api/pedidos/42/pago/paypal/capturar",
            data=json.dumps({"paypalOrderId": "PAY-42"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            json.loads(response.content),
            {"estadoPago": "COMPLETED", "estadoPedido": "confirmado"},
        )
        self.assertEqual(paypal_api_request.call_count, 2)
        self.assertIn(
            ("UPDATE pedidos SET estado = 'confirmado' WHERE id_pedido = %s", [42]),
            [call.args for call in cursor.execute.call_args_list],
        )
        authenticated_user.assert_called_once()

    @override_settings(
        PAYPAL_CLIENT_ID="sandbox-client",
        PAYPAL_CLIENT_SECRET="sandbox-secret",
        PAYPAL_API_URL="https://api-m.sandbox.paypal.com",
    )
    @patch("api.orders._authenticated_user", return_value={"id": 7, "activo": True, "rol": "cliente"})
    @patch(
        "api.orders._paypal_api_request",
        side_effect=[
            {
                "id": "PAY-42",
                "status": "APPROVED",
                "purchase_units": [
                    {
                        "reference_id": "CC-42",
                        "custom_id": "42",
                        "amount": {"value": "12000.00", "currency_code": "COP"},
                    }
                ],
            },
            {
                "id": "PAY-42",
                "status": "COMPLETED",
                "purchase_units": [
                    {
                        "reference_id": "CC-42",
                        "custom_id": "42",
                        "payments": {
                            "captures": [
                                {
                                    "status": "COMPLETED",
                                    "amount": {"value": "1.00", "currency_code": "COP"},
                                }
                            ]
                        },
                    }
                ],
            },
        ],
    )
    @patch("api.orders.connection.cursor")
    def test_payment_amount_must_match_before_order_is_confirmed(
        self, cursor_factory, paypal_api_request, authenticated_user
    ):
        cursor = cursor_factory.return_value.__enter__.return_value
        cursor.fetchone.side_effect = [(7, Decimal("12000.00"), "pendiente", "PayPal")]

        response = self.client.post(
            "/api/pedidos/42/pago/paypal/capturar",
            data=json.dumps({"paypalOrderId": "PAY-42"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(paypal_api_request.call_count, 2)
        self.assertEqual(len(cursor.execute.call_args_list), 1)
        authenticated_user.assert_called_once()

    @override_settings(
        PAYPAL_CLIENT_ID="sandbox-client",
        PAYPAL_CLIENT_SECRET="sandbox-secret",
        PAYPAL_API_URL="https://api-m.sandbox.paypal.com",
    )
    @patch("api.orders._authenticated_user", return_value={"id": 7, "activo": True, "rol": "cliente"})
    @patch(
        "api.orders._paypal_api_request",
        return_value={
            "id": "PAY-42",
            "status": "APPROVED",
            "purchase_units": [
                {
                    "reference_id": "CC-99",
                    "custom_id": "99",
                    "amount": {"value": "12000.00", "currency_code": "COP"},
                }
            ],
        },
    )
    @patch("api.orders.connection.cursor")
    def test_unrelated_paypal_order_is_not_captured(
        self, cursor_factory, paypal_api_request, authenticated_user
    ):
        cursor = cursor_factory.return_value.__enter__.return_value
        cursor.fetchone.return_value = (7, Decimal("12000.00"), "pendiente", "PayPal")

        response = self.client.post(
            "/api/pedidos/42/pago/paypal/capturar",
            data=json.dumps({"paypalOrderId": "PAY-42"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        paypal_api_request.assert_called_once()
        self.assertNotIn("/capture", paypal_api_request.call_args.args[0])
        authenticated_user.assert_called_once()

    @override_settings(
        PAYPAL_CLIENT_ID="sandbox-client",
        PAYPAL_CLIENT_SECRET="sandbox-secret",
        PAYPAL_API_URL="https://api-m.sandbox.paypal.com",
    )
    @patch("api.orders._authenticated_user", return_value={"id": 8, "activo": True, "rol": "cliente"})
    @patch("api.orders._paypal_api_request")
    @patch("api.orders.connection.cursor")
    def test_customer_cannot_capture_another_customers_payment(
        self, cursor_factory, paypal_api_request, authenticated_user
    ):
        cursor_factory.return_value.__enter__.return_value.fetchone.return_value = (
            7,
            Decimal("12000.00"),
            "pendiente",
            "PayPal",
        )

        response = self.client.post(
            "/api/pedidos/42/pago/paypal/capturar",
            data=json.dumps({"paypalOrderId": "PAY-42"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 403)
        paypal_api_request.assert_not_called()
        authenticated_user.assert_called_once()


class UserBulkImportApiTests(TestCase):
    def test_bulk_import_requires_an_admin_session(self):
        response = self.client.post("/api/usuarios/importar")

        self.assertEqual(response.status_code, 401)

    @patch("api.users.connection.cursor")
    @patch("api.users._require_admin", return_value=None)
    def test_user_import_template_is_an_excel_workbook(self, require_admin, cursor_factory):
        cursor_factory.return_value.__enter__.return_value.fetchall.return_value = [("Cédula",)]

        response = self.client.get("/api/usuarios/importar/plantilla")

        self.assertEqual(response.status_code, 200)
        self.assertIn("plantilla_usuarios.xlsx", response["Content-Disposition"])
        workbook = load_workbook(BytesIO(response.content), read_only=True)
        self.assertEqual(
            tuple(cell.value for cell in next(workbook["Usuarios"].iter_rows())),
            ("Nombres", "Apellidos", "NUIP", "Email", "Telefono", "TipoDocumento", "Rol", "Password"),
        )
        workbook.close()
        require_admin.assert_called_once()

    @patch("api.users.connection.cursor")
    def test_document_type_error_lists_choices_and_accepts_common_cedula_name(self, cursor_factory):
        cursor = cursor_factory.return_value.__enter__.return_value
        cursor.fetchall.return_value = [
            (1, "Cédula de ciudadanía"),
            (2, "Cédula de extranjería"),
            (3, "Pasaporte"),
        ]

        self.assertEqual(_resolve_document_type("Cedula"), 1)
        self.assertEqual(_resolve_document_type("3"), 3)
        with self.assertRaisesRegex(ValueError, r"Cédula de ciudadanía \(ID 1\).+Pasaporte \(ID 3\)"):
            _resolve_document_type("Documento inválido")

    @patch("api.users._require_admin", return_value=None)
    @patch("api.users._resolve_document_type", return_value=1)
    @patch("api.users._validate_profile")
    @patch("api.users._store_user")
    def test_bulk_import_creates_new_rows_and_reports_duplicates_and_invalid_rows(
        self, store_user, validate_profile, resolve_document_type, require_admin
    ):
        valid_user = {
            "nombres": "Ana",
            "apellidos": "Pérez",
            "email": "ana@example.com",
            "tipo_documento_id": 1,
        }
        validate_profile.side_effect = [valid_user, valid_user, ValueError("Contraseña inválida.")]
        store_user.side_effect = [123, IntegrityError("duplicate")]
        workbook = create_user_workbook(
            [
                ("Ana", "Pérez", "12345678", "ana@example.com", "3001234567", "Cédula", "cliente", "Clave123"),
                ("Ana", "Pérez", "12345678", "ana@example.com", "3001234567", "Cédula", "cliente", "Clave123"),
                ("Luis", "Gómez", "87654321", "luis@example.com", "3001234568", "Cédula", "cliente", "bad"),
            ]
        )

        response = self.client.post("/api/usuarios/importar", {"archivo": workbook})

        self.assertEqual(response.status_code, 200)
        result = json.loads(response.content)
        self.assertEqual(result["creados"], 1)
        self.assertEqual(result["omitidos"], [{"fila": 3, "motivo": "El correo o NUIP ya están registrados."}])
        self.assertEqual(result["errores"], [{"fila": 4, "mensaje": "Contraseña inválida."}])
        self.assertEqual(store_user.call_count, 2)
        self.assertEqual(resolve_document_type.call_count, 3)
        require_admin.assert_called_once()
