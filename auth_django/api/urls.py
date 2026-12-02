from django.urls import include, path

from accounts import views as auth_views
from . import cart, catalog, orders, users


urlpatterns = [
    path("api/auth/", include("accounts.urls")),
    path("login", auth_views.login),
    path("register", auth_views.register),
    path("api/usuarios/register", auth_views.register),
    path("api/usuarios/login", auth_views.login),
    path("api/usuarios", users.user_collection),
    path("api/usuarios/activos", users.users_by_filter, {"filter_name": "activos"}),
    path("api/usuarios/inactivos", users.users_by_filter, {"filter_name": "inactivos"}),
    path("api/usuarios/rol/<str:value>", users.users_by_filter, {"filter_name": "rol"}),
    path("api/usuarios/email/<path:value>", users.users_by_filter, {"filter_name": "email"}),
    path("api/usuarios/<int:user_id>/<str:action>", users.user_detail),
    path("api/usuarios/<int:user_id>", users.user_detail),
    path("api/tipo-documentos", catalog.document_types),
    path("api/categorias/activas", catalog.categories),
    path("api/categorias/<int:category_id>", catalog.categories),
    path("api/categorias", catalog.categories),
    path("api/tallas", catalog.sizes),
    path("api/productos/imagenes/<str:filename>", catalog.product_images),
    path("api/productos/imagenes", catalog.product_images),
    path("api/productos/activos", catalog.products),
    path("api/productos/inactivos", catalog.products),
    path("api/productos/categoria/<int:category_id>", catalog.products),
    path("api/productos/buscar", catalog.products),
    path("api/productos/<int:product_id>/<str:action>", catalog.products),
    path("api/productos/<int:product_id>", catalog.products),
    path("api/productos", catalog.products),
    path("api/pedidos/usuario/<int:value>", orders.orders_by_filter, {"filter_name": "usuario"}),
    path("api/pedidos/estado/<str:value>", orders.orders_by_filter, {"filter_name": "estado"}),
    path("api/pedidos/<int:order_id>/estado/<str:state>", orders.order_detail, {"action": "estado"}),
    path("api/pedidos/<int:order_id>/cancelar", orders.order_detail, {"action": "cancelar"}),
    path("api/pedidos/<int:order_id>", orders.order_detail),
    path("api/pedidos", orders.order_collection),
    path("api/carrito/buscar", cart.cart_by_filter, {"filter_name": "buscar"}),
    path("api/carrito/usuario/<int:user_id>", cart.cart_item),
    path("api/carrito/<int:item_id>", cart.cart_item),
    path("api/carrito", cart.cart_collection),
]
