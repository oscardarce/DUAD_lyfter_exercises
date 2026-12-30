"""
Rutas del módulo de carritos (/carts).

Permite crear carritos, administrar sus productos, retomar carritos abiertos
(?status=open) y eliminar carritos no finalizados.
"""

from flask import g, jsonify, request

from auth import assert_owner_or_admin, require_auth, resolve_user_filter
from exceptions import APIError
from validators import (
    parse_integer,
    serialize,
    validate_cart_item_add,
    validate_cart_item_update,
    validate_cart_status_filter,
)


def register_cart_routes(app, services):
    cart_manager = services["cart_manager"]

    def _check_cart(cart_id):
        cart = cart_manager.get_cart_by_id(cart_id)
        assert_owner_or_admin(
            cart,
            "Carrito no encontrado",
            "No tiene permisos para acceder a este carrito",
        )
        return cart

    @app.post("/carts")
    @require_auth("admin", "client")
    def create_cart():
        raw_body = request.get_json(silent=True)
        if raw_body is not None and not isinstance(raw_body, dict):
            raise APIError("Debe enviar un objeto JSON válido")

        data = raw_body or {}
        if g.identity["role"] == "admin" and data.get("user_id") is not None:
            user_id = parse_integer(data["user_id"], "user_id", minimum=1)
        else:
            user_id = g.identity["id"]

        cart = cart_manager.create_cart(user_id)
        return (
            jsonify(message="Carrito creado correctamente", cart=serialize(cart)),
            201,
        )

    @app.get("/carts")
    @require_auth("admin", "client")
    def get_carts():
        status_filter = validate_cart_status_filter(request.args.get("status"))
        carts = cart_manager.get_carts(
            user_id=resolve_user_filter(), status=status_filter
        )
        return jsonify(carts=serialize(carts)), 200

    @app.get("/carts/<int:cart_id>")
    @require_auth("admin", "client")
    def get_cart_by_id(cart_id):
        return jsonify(cart=serialize(_check_cart(cart_id))), 200

    @app.post("/carts/<int:cart_id>/items")
    @require_auth("admin", "client")
    def add_cart_item(cart_id):
        _check_cart(cart_id)
        payload = validate_cart_item_add()
        updated = cart_manager.add_item(
            cart_id, payload["product_id"], payload["quantity"]
        )
        return (
            jsonify(
                message="Producto agregado al carrito correctamente",
                cart=serialize(updated),
            ),
            200,
        )

    @app.put("/carts/<int:cart_id>/items/<int:product_id>")
    @require_auth("admin", "client")
    def update_cart_item(cart_id, product_id):
        _check_cart(cart_id)
        quantity = validate_cart_item_update()
        updated = cart_manager.update_item_quantity(cart_id, product_id, quantity)
        return (
            jsonify(
                message="Cantidad actualizada correctamente",
                cart=serialize(updated),
            ),
            200,
        )

    @app.delete("/carts/<int:cart_id>/items/<int:product_id>")
    @require_auth("admin", "client")
    def remove_cart_item(cart_id, product_id):
        _check_cart(cart_id)
        updated = cart_manager.remove_item(cart_id, product_id)
        return (
            jsonify(
                message="Producto eliminado del carrito correctamente",
                cart=serialize(updated),
            ),
            200,
        )

    @app.delete("/carts/<int:cart_id>")
    @require_auth("admin", "client")
    def delete_cart(cart_id):
        _check_cart(cart_id)
        deleted_id = cart_manager.delete_cart(cart_id)
        return (
            jsonify(message="Carrito eliminado correctamente", id=deleted_id),
            200,
        )
