"""Tests de ventas (checkout), facturas por número, devoluciones y CRUD admin."""


def test_checkout_reduces_stock_preserves_snapshot_and_handles_return(
    client, admin_auth, client_auth, sample_products, valid_checkout_payload
):
    p1, p2 = sample_products
    c_headers = client_auth["headers"]
    a_headers = admin_auth["headers"]

    cart_id = client.post("/carts", headers=c_headers).get_json()["cart"]["id"]
    client.post(
        f"/carts/{cart_id}/items",
        json={"product_id": p1["id"], "quantity": 2},
        headers=c_headers,
    )
    client.post(
        f"/carts/{cart_id}/items",
        json={"product_id": p2["id"], "quantity": 3},
        headers=c_headers,
    )

    # Checkout exitoso
    checkout = client.post(
        f"/carts/{cart_id}/checkout",
        json=valid_checkout_payload,
        headers=c_headers,
    )
    assert checkout.status_code == 201
    invoice = checkout.get_json()["invoice"]
    inv_num = invoice["invoice_number"]
    assert inv_num.startswith("FAC-")
    assert invoice["status"] == "paid"
    assert invoice["total"] == "55000.00"  # 2*20000 + 3*5000

    # Stock descontado correctamente
    assert client.get(f"/products/{p1['id']}", headers=c_headers).get_json()["product"]["stock"] == 8
    assert client.get(f"/products/{p2['id']}", headers=c_headers).get_json()["product"]["stock"] == 1

    # Doble checkout del mismo carrito -> 409
    dup = client.post(
        f"/carts/{cart_id}/checkout",
        json=valid_checkout_payload,
        headers=c_headers,
    )
    assert dup.status_code == 409
    assert dup.get_json()["error"] == "El carrito ya fue finalizado y no puede modificarse"

    # Cambiar el precio en catálogo NO altera el snapshot histórico de la factura
    client.put(f"/products/{p1['id']}", json={"price": "99999.00"}, headers=a_headers)
    fetched = client.get(f"/invoices/{inv_num}", headers=c_headers)
    assert fetched.status_code == 200
    fetched_inv = fetched.get_json()["invoice"]
    assert fetched_inv["total"] == "55000.00"
    p1_item = next(i for i in fetched_inv["items"] if i["product_id"] == p1["id"])
    assert p1_item["unit_price"] == "20000.00"

    # Devolución restaura stock y marca returned_at
    ret = client.post(f"/invoices/{inv_num}/return", headers=c_headers)
    assert ret.status_code == 200
    assert ret.get_json()["invoice"]["status"] == "returned"
    assert ret.get_json()["invoice"]["returned_at"] is not None
    assert client.get(f"/products/{p1['id']}", headers=c_headers).get_json()["product"]["stock"] == 10
    assert client.get(f"/products/{p2['id']}", headers=c_headers).get_json()["product"]["stock"] == 4

    # Segunda devolución bloqueada (409) sin duplicar stock
    ret2 = client.post(f"/invoices/{inv_num}/return", headers=c_headers)
    assert ret2.status_code == 409
    assert ret2.get_json()["error"] == "La factura ya fue devuelta anteriormente"
    assert client.get(f"/products/{p1['id']}", headers=c_headers).get_json()["product"]["stock"] == 10


def test_checkout_error_cases_and_atomic_rollback(
    client, admin_auth, client_auth, other_client_auth, sample_products, valid_checkout_payload
):
    p1, p2 = sample_products
    c_headers = client_auth["headers"]

    # Carrito vacío -> 400
    empty_cart = client.post("/carts", headers=c_headers).get_json()["cart"]["id"]
    res = client.post(
        f"/carts/{empty_cart}/checkout",
        json=valid_checkout_payload,
        headers=c_headers,
    )
    assert res.status_code == 400
    assert res.get_json()["error"] == "El carrito está vacío y no puede convertirse en venta"

    # Otro cliente intentando hacer checkout de un carrito ajeno -> 403
    forbidden = client.post(
        f"/carts/{empty_cart}/checkout",
        json=valid_checkout_payload,
        headers=other_client_auth["headers"],
    )
    assert forbidden.status_code == 403
    assert forbidden.get_json()["error"] == "No tiene permisos para finalizar este carrito"

    # Método de pago inválido -> 400
    bad_payment = {
        **valid_checkout_payload,
        "payment": {"method": "efectivo", "reference": "123", "holder_name": "A"},
    }
    res = client.post(
        f"/carts/{empty_cart}/checkout", json=bad_payment, headers=c_headers
    )
    assert res.status_code == 400
    assert "payment.method debe ser uno de" in res.get_json()["error"]

    # Rollback atómico: p1 tiene stock OK pero p2 se queda sin stock antes del checkout
    client.post(
        f"/carts/{empty_cart}/items",
        json={"product_id": p1["id"], "quantity": 2},
        headers=c_headers,
    )
    client.post(
        f"/carts/{empty_cart}/items",
        json={"product_id": p2["id"], "quantity": 3},
        headers=c_headers,
    )
    # Admin baja el stock de p2 por debajo de lo que había en el carrito
    client.put(f"/products/{p2['id']}", json={"stock": 1}, headers=admin_auth["headers"])

    fail_checkout = client.post(
        f"/carts/{empty_cart}/checkout",
        json=valid_checkout_payload,
        headers=c_headers,
    )
    assert fail_checkout.status_code == 409
    assert fail_checkout.get_json()["error"] == "Inventario insuficiente"
    # Verificar rollback: p1 conserva su stock original (10) y el carrito sigue abierto
    assert client.get(f"/products/{p1['id']}", headers=c_headers).get_json()["product"]["stock"] == 10
    assert client.get(f"/carts/{empty_cart}", headers=c_headers).get_json()["cart"]["status"] == "open"
    assert len(client.get("/invoices", headers=c_headers).get_json()["invoices"]) == 0


def test_invoice_isolation_and_admin_crud(
    client, admin_auth, client_auth, other_client_auth, sample_products, valid_checkout_payload
):
    p1, _ = sample_products
    a_headers = admin_auth["headers"]
    c1_headers = client_auth["headers"]
    c2_headers = other_client_auth["headers"]

    # Cliente no puede usar endpoints administrativos de facturas -> 403
    admin_payload = {
        "user_id": client_auth["user"]["id"],
        "invoice_number": "FAC-ADMIN-001",
        # Producto repetido a propósito para verificar agrupación en una sola línea
        "items": [
            {"product_id": p1["id"], "quantity": 1},
            {"product_id": p1["id"], "quantity": 2},
        ],
        **valid_checkout_payload,
    }
    assert client.post("/invoices", json=admin_payload, headers=c1_headers).status_code == 403

    # Admin crea factura directa -> 201 y descuenta 3 unidades agrupadas
    created = client.post("/invoices", json=admin_payload, headers=a_headers)
    assert created.status_code == 201
    inv = created.get_json()["invoice"]
    assert len(inv["items"]) == 1
    assert inv["items"][0]["quantity"] == 3
    assert inv["total"] == "60000.00"
    assert client.get(f"/products/{p1['id']}", headers=a_headers).get_json()["product"]["stock"] == 7

    # Número de factura duplicado -> 409
    dup_num = client.post("/invoices", json=admin_payload, headers=a_headers)
    assert dup_num.status_code == 409
    assert dup_num.get_json()["error"] == "Ya existe una factura con ese número"

    # Aislamiento: cliente2 no puede consultar ni devolver factura de cliente1 -> 403
    assert client.get("/invoices/FAC-ADMIN-001", headers=c2_headers).status_code == 403
    assert client.post("/invoices/FAC-ADMIN-001/return", headers=c2_headers).status_code == 403
    assert client.get("/invoices/FAC-NO-EXISTE", headers=a_headers).status_code == 404

    # Admin actualiza dirección de facturación -> 200; body vacío -> 400
    assert client.put("/invoices/FAC-ADMIN-001", json={}, headers=a_headers).status_code == 400
    upd = client.put(
        "/invoices/FAC-ADMIN-001",
        json={
            "billing_address": {
                "street": "Calle Nueva 99",
                "city": "Heredia",
                "zip_code": "40101",
            }
        },
        headers=a_headers,
    )
    assert upd.status_code == 200
    assert upd.get_json()["invoice"]["billing_address"]["city"] == "Heredia"

    # Cliente no puede editar ni eliminar -> 403
    assert (
        client.put(
            "/invoices/FAC-ADMIN-001",
            json={"billing_address": valid_checkout_payload["billing_address"]},
            headers=c1_headers,
        ).status_code
        == 403
    )
    assert client.delete("/invoices/FAC-ADMIN-001", headers=c1_headers).status_code == 403

    # Admin elimina factura pagada -> 200, restaura stock (7 -> 10) y repetir -> 404
    deleted = client.delete("/invoices/FAC-ADMIN-001", headers=a_headers)
    assert deleted.status_code == 200
    assert deleted.get_json()["invoice_number"] == "FAC-ADMIN-001"
    assert client.get(f"/products/{p1['id']}", headers=a_headers).get_json()["product"]["stock"] == 10
    assert client.delete("/invoices/FAC-ADMIN-001", headers=a_headers).status_code == 404


def test_deleting_returned_invoice_does_not_double_restore_stock(
    client, admin_auth, client_auth, sample_products, valid_checkout_payload
):
    p1, _ = sample_products
    a_headers = admin_auth["headers"]
    c_headers = client_auth["headers"]

    # Comprar 2 unidades (stock 10 -> 8)
    cart_id = client.post("/carts", headers=c_headers).get_json()["cart"]["id"]
    client.post(
        f"/carts/{cart_id}/items",
        json={"product_id": p1["id"], "quantity": 2},
        headers=c_headers,
    )
    inv_num = client.post(
        f"/carts/{cart_id}/checkout",
        json=valid_checkout_payload,
        headers=c_headers,
    ).get_json()["invoice"]["invoice_number"]
    assert client.get(f"/products/{p1['id']}", headers=a_headers).get_json()["product"]["stock"] == 8

    # Devolver factura (stock 8 -> 10)
    assert client.post(f"/invoices/{inv_num}/return", headers=c_headers).status_code == 200
    assert client.get(f"/products/{p1['id']}", headers=a_headers).get_json()["product"]["stock"] == 10

    # Eliminar factura ya devuelta NO debe volver a sumar stock (se mantiene en 10)
    assert client.delete(f"/invoices/{inv_num}", headers=a_headers).status_code == 200
    assert client.get(f"/products/{p1['id']}", headers=a_headers).get_json()["product"]["stock"] == 10
