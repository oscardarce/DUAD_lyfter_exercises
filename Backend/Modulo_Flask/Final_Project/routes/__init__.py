from routes.auth_routes import register_auth_routes
from routes.cart_routes import register_cart_routes
from routes.invoice_routes import register_invoice_routes
from routes.product_routes import register_product_routes
from routes.user_routes import register_user_routes

__all__ = [
    "register_auth_routes",
    "register_cart_routes",
    "register_invoice_routes",
    "register_product_routes",
    "register_user_routes",
]
