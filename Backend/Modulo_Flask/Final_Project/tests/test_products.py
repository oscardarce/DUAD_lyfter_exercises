"""Tests de endpoints y reglas de negocio para el módulo de productos."""


def test_products_require_authentication(client):
    res = client.get("/products")
    assert res.status_code == 401
    assert res.get_json()["error"] == "Se requiere un token de autenticación"


def test_admin_creates_products_and_rejects_invalid_payloads(client, admin_auth):
    headers = admin_auth["headers"]

    ok = client.post(
        "/products",
        json={
            "name": "Juguete mordedor perro",
            "price": "3500.50",
            "stock": 7,
        },
        headers=headers,
    )
    assert ok.status_code == 201
    product = ok.get_json()["product"]
    assert product["price"] == "3500.50"
    assert product["stock"] == 7
    assert product["description"] is None
    assert product["date_of_entry"] is not None

    invalid_cases = [
        ({"name": "   ", "price": 100, "stock": 1}, "name debe ser un texto no vacío"),
        ({"name": "Item", "price": -5, "stock": 1}, "price debe ser un número mayor o igual a 0"),
        ({"name": "Item", "price": 100, "stock": -1}, "stock debe ser un número entero mayor o igual a 0"),
        ({"name": "Item", "price": 100, "stock": True}, "stock debe ser un número entero mayor o igual a 0"),
        (
            {"name": "Item", "price": 100, "stock": 1, "date_of_entry": "31-12-2026"},
            "date_of_entry debe tener el formato YYYY-MM-DD",
        ),
    ]
    for payload, expected_error in invalid_cases:
        res = client.post("/products", json=payload, headers=headers)
        assert res.status_code == 400
        assert res.get_json()["error"] == expected_error


def test_client_can_read_products_but_cannot_modify(
    client, client_auth, sample_products
):
    p1, _ = sample_products
    headers = client_auth["headers"]

    list_res = client.get("/products", headers=headers)
    assert list_res.status_code == 200
    assert len(list_res.get_json()["products"]) == 2

    detail_res = client.get(f"/products/{p1['id']}", headers=headers)
    assert detail_res.status_code == 200
    assert detail_res.get_json()["product"]["name"] == p1["name"]

    missing = client.get("/products/9999", headers=headers)
    assert missing.status_code == 404
    assert missing.get_json()["error"] == "Producto no encontrado"

    for res in [
        client.post(
            "/products",
            json={"name": "Nuevo", "price": 1000, "stock": 1},
            headers=headers,
        ),
        client.put(f"/products/{p1['id']}", json={"stock": 50}, headers=headers),
        client.delete(f"/products/{p1['id']}", headers=headers),
    ]:
        assert res.status_code == 403
        assert (
            res.get_json()["error"]
            == "No tiene permisos para realizar esta operación"
        )


def test_admin_updates_and_deletes_products(client, admin_auth, sample_products):
    p1, p2 = sample_products
    headers = admin_auth["headers"]

    # Actualización parcial válida
    upd = client.put(
        f"/products/{p1['id']}",
        json={"price": "22500.00", "stock": 15},
        headers=headers,
    )
    assert upd.status_code == 200
    assert upd.get_json()["product"]["price"] == "22500.00"
    assert upd.get_json()["product"]["stock"] == 15
    assert upd.get_json()["product"]["name"] == p1["name"]

    # Actualización vacía o inexistente
    assert client.put(f"/products/{p1['id']}", json={}, headers=headers).status_code == 400
    not_found = client.put("/products/9999", json={"stock": 2}, headers=headers)
    assert not_found.status_code == 404
    assert not_found.get_json()["error"] == "Producto no encontrado"

    # Eliminar producto sin facturas
    deleted = client.delete(f"/products/{p2['id']}", headers=headers)
    assert deleted.status_code == 200
    assert deleted.get_json()["id"] == p2["id"]
    assert client.delete(f"/products/{p2['id']}", headers=headers).status_code == 404


def test_cannot_delete_product_used_in_invoice(
    client, admin_auth, client_auth, sample_products, valid_checkout_payload
):
    p1, _ = sample_products

    # El cliente compra p1 para generar una factura que lo referencia.
    cart_id = client.post("/carts", headers=client_auth["headers"]).get_json()["cart"]["id"]
    client.post(
        f"/carts/{cart_id}/items",
        json={"product_id": p1["id"], "quantity": 1},
        headers=client_auth["headers"],
    )
    assert (
        client.post(
            f"/carts/{cart_id}/checkout",
            json=valid_checkout_payload,
            headers=client_auth["headers"],
        ).status_code
        == 201
    )

    res = client.delete(f"/products/{p1['id']}", headers=admin_auth["headers"])
    assert res.status_code == 409
    assert (
        res.get_json()["error"]
        == "El producto no puede eliminarse porque aparece en una factura"
    )
