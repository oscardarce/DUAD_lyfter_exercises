from flask import Flask, jsonify
from werkzeug.exceptions import HTTPException

from cache import CacheManager, EntityCache, InvoiceCache
from config import INVOICE_CACHE_TTL, PRODUCT_CACHE_TTL
from db_connection import DbConnection
from exceptions import AppError
from jwt_manager import JWT_Manager
from managers import CartManager, InvoiceManager, ProductManager, UserManager
from routes import (
    register_auth_routes,
    register_cart_routes,
    register_invoice_routes,
    register_product_routes,
    register_user_routes,
)


def register_error_handlers(app):
    #(APIError/DomainError) y unhappy paths a JSON.

    @app.errorhandler(AppError)
    def handle_app_error(error):
        return jsonify(error=error.message, **error.details), error.status

    @app.errorhandler(Exception)
    def handle_unexpected_error(error):
        if isinstance(error, HTTPException):
            return jsonify(error=error.description), error.code
        app.logger.exception("Error inesperado", exc_info=error)
        return jsonify(error="Ocurrió un error interno"), 500


def create_app(
    db_connection=None,
    jwt_manager=None,
    cache_manager=None,
    setup_db=True,
):
    app = Flask("pet-ecommerce-api")

    connection = db_connection or DbConnection()
    if setup_db:
        connection.setup_database()

    jwt_mgr = jwt_manager or JWT_Manager()
    cache_mgr = cache_manager if cache_manager is not None else CacheManager()

    services = {
        "db_connection": connection,
        "jwt_manager": jwt_mgr,
        "cache_manager": cache_mgr,
        "product_cache": EntityCache(
            cache_mgr, "products", default_ttl=PRODUCT_CACHE_TTL
        ),
        "invoice_cache": InvoiceCache(
            cache_mgr, default_ttl=INVOICE_CACHE_TTL
        ),
        "user_manager": UserManager(connection.Session),
        "product_manager": ProductManager(connection.Session),
        "cart_manager": CartManager(connection.Session),
        "invoice_manager": InvoiceManager(connection.Session),
    }
    app.config["SERVICES"] = services

    register_error_handlers(app)

    @app.get("/")
    def healthcheck():
        return jsonify(status="ok", service="pet-ecommerce-api"), 200

    register_auth_routes(app, services)
    register_user_routes(app, services)
    register_product_routes(app, services)
    register_cart_routes(app, services)
    register_invoice_routes(app, services)

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(debug=True)
