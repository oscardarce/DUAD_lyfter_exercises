"""Tests de endpoints y reglas de negocio para el módulo de carritos."""


def test_cart_lifecycle_items_and_resume_open_carts(
    client, client_auth, sample_products, valid_checkout_payload
):
    p1, p2 = sample_products
    headers = client_auth["headers"]

    # Crear dos carritos: uno se finalizará y el otro quedará abierto para retomarlo.
    cart1 = client.post("/carts", headers=headers).get_json()["cart"]
    cart2 = client.post("/carts", headers=headers).get_json()["cart"]
    assert cart1["status"] == "open"
    assert cart2["status"] == "open"

    # Agregar el mismo producto dos veces acumula cantidad sin duplicar la fila.
    client.post(
        f"/carts/{cart1['id']}/items",
        json={"product_id": p1["id"], "quantity": 2},
        headers=headers,
    )
    res = client.post(
        f"/carts/{cart1['id']}/items",
        json={"product_id": p1["id"], "quantity": 1},
        headers=headers,
    )
    assert res.status_code == 200
    items = res.get_json()["cart"]["items"]
    assert len(items) == 1
    assert items[0]["quantity"] == 3

    # Agregar p2, modificar cantidad, quitar y volver a agregar.
    client.post(
        f"/carts/{cart1['id']}/items",
        json={"product_id": p2["id"], "quantity": 1},
        headers=headers,
    )
    upd = client.put(
        f"/carts/{cart1['id']}/items/{p2['id']}",
        json={"quantity": 2},
        headers=headers,
    )
    assert upd.status_code == 200
    assert upd.get_json()["cart"]["estimated_total"] == "70000.00"

    removed = client.delete(
        f"/carts/{cart1['id']}/items/{p2['id']}", headers=headers
    )
    assert removed.status_code == 200
    assert len(removed.get_json()["cart"]["items"]) == 1

    # Finalizar cart1 y comprobar que cart2 sigue disponible en ?status=open.
    assert (
        client.post(
            f"/carts/{cart1['id']}/checkout",
            json=valid_checkout_payload,
            headers=headers,
        ).status_code
        == 201
    )

    open_carts = client.get("/carts?status=open", headers=headers).get_json()["carts"]
    assert len(open_carts) == 1
    assert open_carts[0]["id"] == cart2["id"]

    # Retomar cart2 y eliminar carrito abierto
    assert client.get(f"/carts/{cart2['id']}", headers=headers).status_code == 200
    assert client.delete(f"/carts/{cart2['id']}", headers=headers).status_code == 200


def test_cart_error_cases_and_stock_validation(
    client, admin_auth, client_auth, sample_products, valid_checkout_payload
):
    p1, p2 = sample_products
    headers = client_auth["headers"]

    # Admin intentando crear carrito para usuario inexistente -> 404
    bad_user = client.post(
        "/carts", json={"user_id": 9999}, headers=admin_auth["headers"]
    )
    assert bad_user.status_code == 404
    assert bad_user.get_json()["error"] == "Usuario no encontrado"

    # Filtro de status inválido -> 400
    bad_status = client.get("/carts?status=cancelado", headers=headers)
    assert bad_status.status_code == 400
    assert "status debe ser uno de" in bad_status.get_json()["error"]

    cart_id = client.post("/carts", headers=headers).get_json()["cart"]["id"]

    # Producto inexistente -> 404
    missing_prod = client.post(
        f"/carts/{cart_id}/items",
        json={"product_id": 9999, "quantity": 1},
        headers=headers,
    )
    assert missing_prod.status_code == 404
    assert missing_prod.get_json()["error"] == "Producto no encontrado"

    # Stock insuficiente al agregar -> 409 con detalles
    no_stock = client.post(
        f"/carts/{cart_id}/items",
        json={"product_id": p2["id"], "quantity": 99},
        headers=headers,
    )
    assert no_stock.status_code == 409
    assert no_stock.get_json()["error"] == "Inventario insuficiente"
    assert no_stock.get_json()["available"] == 4

    # Modificar o quitar ítem que no está en el carrito -> 404
    not_in_cart = client.put(
        f"/carts/{cart_id}/items/{p1['id']}",
        json={"quantity": 1},
        headers=headers,
    )
    assert not_in_cart.status_code == 404
    assert not_in_cart.get_json()["error"] == "El producto no se encuentra en el carrito"

    # Completar carrito e intentar modificarlo o eliminarlo -> 409
    client.post(
        f"/carts/{cart_id}/items",
        json={"product_id": p1["id"], "quantity": 1},
        headers=headers,
    )
    client.post(
        f"/carts/{cart_id}/checkout",
        json=valid_checkout_payload,
        headers=headers,
    )

    for res in [
        client.post(
            f"/carts/{cart_id}/items",
            json={"product_id": p1["id"], "quantity": 1},
            headers=headers,
        ),
        client.delete(f"/carts/{cart_id}", headers=headers),
    ]:
        assert res.status_code == 409
        assert (
            res.get_json()["error"]
            == "El carrito ya fue finalizado y no puede modificarse"
        )


def test_client_cannot_access_another_clients_cart(
    client, client_auth, other_client_auth, sample_products
):
    p1, _ = sample_products
    cart_id = client.post("/carts", headers=client_auth["headers"]).get_json()["cart"]["id"]

    other = other_client_auth["headers"]
    for res in [
        client.get(f"/carts/{cart_id}", headers=other),
        client.post(
            f"/carts/{cart_id}/items",
            json={"product_id": p1["id"], "quantity": 1},
            headers=other,
        ),
        client.delete(f"/carts/{cart_id}", headers=other),
    ]:
        assert res.status_code == 403
        assert (
            res.get_json()["error"]
            == "No tiene permisos para acceder a este carrito"
        )
