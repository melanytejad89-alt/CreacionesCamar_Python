from unittest.mock import patch

from django.test import TestCase

from .users import _validate_profile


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
