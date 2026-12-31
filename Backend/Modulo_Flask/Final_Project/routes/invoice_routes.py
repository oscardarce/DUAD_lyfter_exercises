from flask import jsonify, request

from auth import assert_owner_or_admin, require_auth, resolve_user_filter
from exceptions import APIError
from validators import (
    serialize,
    validate_admin_invoice_create,
    validate_admin_invoice_update,
    validate_checkout,
    validate_invoice_status_filter,
)


def register_invoice_routes(app, services):
    cart_manager = services["cart_manager"]
    invoice_manager = services["invoice_manager"]
    product_cache = services["product_cache"]
    invoice_cache = services["invoice_cache"]

    def _check_invoice(invoice_number):
        invoice = invoice_manager.get_invoice_by_number(invoice_number)
        assert_owner_or_admin(
            invoice,
            "Factura no encontrada",
            "No tiene permisos para acceder a esta factura",
        )
        return invoice

    def _invalidate_sale_caches(invoice):
        # Una venta o devolución modifica el stock de productos y el listado/detalle de facturas.
        product_cache.invalidate_many(
            [item["product_id"] for item in invoice["items"]]
        )
        invoice_cache.invalidate_for_user(
            invoice["user_id"], invoice["invoice_number"]
        )

    @app.post("/carts/<int:cart_id>/checkout")
    @require_auth("admin", "client")
    def checkout_cart(cart_id):
        cart = cart_manager.get_cart_by_id(cart_id)
        assert_owner_or_admin(
            cart,
            "Carrito no encontrado",
            "No tiene permisos para finalizar este carrito",
        )

        payload = validate_checkout()
        invoice = invoice_manager.checkout_cart(cart_id, **payload)
        _invalidate_sale_caches(invoice)
        return (
            jsonify(
                message="Venta realizada correctamente",
                invoice=serialize(invoice),
            ),
            201,
        )

    @app.get("/invoices")
    @require_auth("admin", "client")
    def get_invoices():
        status_filter = validate_invoice_status_filter(request.args.get("status"))
        user_id = resolve_user_filter()

        cached = invoice_cache.get_list(user_id=user_id, status=status_filter)
        if cached is not None:
            return jsonify(invoices=cached), 200, {"X-Cache": "HIT"}

        invoices = serialize(
            invoice_manager.get_invoices(user_id=user_id, status=status_filter)
        )
        invoice_cache.store_list(invoices, user_id=user_id, status=status_filter)
        return jsonify(invoices=invoices), 200, {"X-Cache": "MISS"}

    @app.get("/invoices/<string:invoice_number>")
    @require_auth("admin", "client")
    def get_invoice_by_number(invoice_number):
        cached = invoice_cache.get_detail(invoice_number)
        if cached is not None:
            # Validamos permisos incluso al servir desde caché para evitar fugas entre clientes.
            assert_owner_or_admin(
                cached,
                "Factura no encontrada",
                "No tiene permisos para acceder a esta factura",
            )
            return jsonify(invoice=cached), 200, {"X-Cache": "HIT"}

        invoice = _check_invoice(invoice_number)
        serialized = serialize(invoice)
        invoice_cache.store_detail(invoice_number, serialized)
        return jsonify(invoice=serialized), 200, {"X-Cache": "MISS"}

    @app.post("/invoices/<string:invoice_number>/return")
    @require_auth("admin", "client")
    def return_invoice(invoice_number):
        _check_invoice(invoice_number)
        returned = invoice_manager.return_invoice(invoice_number)
        _invalidate_sale_caches(returned)
        return (
            jsonify(
                message="Devolución procesada correctamente y stock restaurado",
                invoice=serialize(returned),
            ),
            200,
        )

    # --- CRUD administrativo de facturas (solo admin) ---
    @app.post("/invoices")
    @require_auth("admin")
    def create_invoice():
        payload = validate_admin_invoice_create()
        invoice = invoice_manager.create_invoice(**payload)
        _invalidate_sale_caches(invoice)
        return (
            jsonify(
                message="Factura creada correctamente",
                invoice=serialize(invoice),
            ),
            201,
        )

    @app.put("/invoices/<string:invoice_number>")
    @require_auth("admin")
    def update_invoice(invoice_number):
        updates = validate_admin_invoice_update()
        invoice = invoice_manager.update_invoice(invoice_number, **updates)
        if not invoice:
            raise APIError("Factura no encontrada", 404)
        invoice_cache.invalidate_for_user(
            invoice["user_id"], invoice["invoice_number"]
        )
        return (
            jsonify(
                message="Factura actualizada correctamente",
                invoice=serialize(invoice),
            ),
            200,
        )

    @app.delete("/invoices/<string:invoice_number>")
    @require_auth("admin")
    def delete_invoice(invoice_number):
        deleted = invoice_manager.delete_invoice(invoice_number)
        if deleted is None:
            raise APIError("Factura no encontrada", 404)
        invoice_cache.invalidate_for_user(
            deleted["user_id"], deleted["invoice_number"]
        )
        if deleted["restored_product_ids"]:
            product_cache.invalidate_many(deleted["restored_product_ids"])
        return (
            jsonify(
                message="Factura eliminada correctamente",
                invoice_number=deleted["invoice_number"],
            ),
            200,
        )
