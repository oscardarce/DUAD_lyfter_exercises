"""
Rutas del módulo de productos (/products) con caché en Redis.

- Lectura (GET): permitida para 'admin' y 'client', cacheada con TTL.
- Escritura (POST, PUT, DELETE): solo 'admin', invalida las keys afectadas.
"""

from flask import jsonify

from auth import require_auth
from exceptions import APIError
from validators import (
    serialize,
    validate_product_create,
    validate_product_update,
)


def register_product_routes(app, services):
    product_manager = services["product_manager"]
    product_cache = services["product_cache"]

    @app.get("/products")
    @require_auth("admin", "client")
    def get_products():
        cached = product_cache.get_list()
        if cached is not None:
            return jsonify(products=cached), 200, {"X-Cache": "HIT"}

        products = serialize(product_manager.get_all_products())
        product_cache.store_list(products)
        return jsonify(products=products), 200, {"X-Cache": "MISS"}

    @app.get("/products/<int:product_id>")
    @require_auth("admin", "client")
    def get_product_by_id(product_id):
        cached = product_cache.get_detail(product_id)
        if cached is not None:
            return jsonify(product=cached), 200, {"X-Cache": "HIT"}

        product = product_manager.get_product_by_id(product_id)
        if not product:
            raise APIError("Producto no encontrado", 404)

        serialized = serialize(product)
        product_cache.store_detail(product_id, serialized)
        return jsonify(product=serialized), 200, {"X-Cache": "MISS"}

    @app.post("/products")
    @require_auth("admin")
    def create_product():
        payload = validate_product_create()
        product = product_manager.create_product(**payload)
        product_cache.invalidate_list()
        return (
            jsonify(
                message="Producto creado correctamente",
                product=serialize(product),
            ),
            201,
        )

    @app.put("/products/<int:product_id>")
    @require_auth("admin")
    def update_product(product_id):
        updates = validate_product_update()
        product = product_manager.update_product(product_id, **updates)
        if not product:
            raise APIError("Producto no encontrado", 404)
        product_cache.invalidate(product_id)
        return (
            jsonify(
                message="Producto actualizado correctamente",
                product=serialize(product),
            ),
            200,
        )

    @app.delete("/products/<int:product_id>")
    @require_auth("admin")
    def delete_product(product_id):
        deleted_id = product_manager.delete_product(product_id)
        if deleted_id is None:
            raise APIError("Producto no encontrado", 404)
        product_cache.invalidate(deleted_id)
        return (
            jsonify(
                message="Producto eliminado correctamente",
                id=deleted_id,
            ),
            200,
        )
