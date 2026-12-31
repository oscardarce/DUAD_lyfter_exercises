"""Tests de caché en Redis: hits/misses, TTL, invalidación, seguridad y fallback."""

import redis

from cache import CacheManager
from config import INVOICE_CACHE_TTL, PRODUCT_CACHE_TTL
from main import create_app


class BrokenRedis:
    """Simula un servidor Redis caído para verificar fallback hacia PostgreSQL."""

    def get(self, _key):
        raise redis.ConnectionError("Redis no disponible")

    def set(self, _key, _value):
        raise redis.ConnectionError("Redis no disponible")

    def setex(self, _key, _ttl, _value):
        raise redis.ConnectionError("Redis no disponible")

    def delete(self, *_keys):
        raise redis.ConnectionError("Redis no disponible")


def test_product_cache_hit_miss_ttl_and_invalidation(
    client, admin_auth, client_auth, sample_products, fake_redis
):
    p1, p2 = sample_products
    c_headers = client_auth["headers"]
    a_headers = admin_auth["headers"]

    # Lista: MISS -> guarda con TTL -> HIT
    first = client.get("/products", headers=c_headers)
    assert first.headers["X-Cache"] == "MISS"
    assert fake_redis.ttls["products:list"] == PRODUCT_CACHE_TTL

    second = client.get("/products", headers=c_headers)
    assert second.headers["X-Cache"] == "HIT"

    # Detalle: MISS -> HIT
    assert client.get(f"/products/{p1['id']}", headers=c_headers).headers["X-Cache"] == "MISS"
    assert client.get(f"/products/{p1['id']}", headers=c_headers).headers["X-Cache"] == "HIT"
    assert client.get(f"/products/{p2['id']}", headers=c_headers).headers["X-Cache"] == "MISS"

    # PUT sobre p1 invalida p1 y la lista, pero NO invalida p2
    client.put(f"/products/{p1['id']}", json={"stock": 25}, headers=a_headers)
    assert client.get(f"/products/{p1['id']}", headers=c_headers).headers["X-Cache"] == "MISS"
    assert client.get("/products", headers=c_headers).headers["X-Cache"] == "MISS"
    assert client.get(f"/products/{p2['id']}", headers=c_headers).headers["X-Cache"] == "HIT"

    # DELETE sobre p2 invalida p2 y la lista
    client.delete(f"/products/{p2['id']}", headers=a_headers)
    assert f"products:{p2['id']}" not in fake_redis.store
    assert "products:list" not in fake_redis.store


def test_invoice_cache_isolation_security_and_sale_invalidation(
    client,
    admin_auth,
    client_auth,
    other_client_auth,
    sample_products,
    valid_checkout_payload,
    fake_redis,
):
    p1, _ = sample_products
    a_headers = admin_auth["headers"]
    c1_headers = client_auth["headers"]
    c2_headers = other_client_auth["headers"]

    # Pre-calentar caché de productos y listados de facturas para c1, c2 y admin
    client.get(f"/products/{p1['id']}", headers=c1_headers)
    assert client.get(f"/products/{p1['id']}", headers=c1_headers).headers["X-Cache"] == "HIT"
    client.get("/invoices", headers=c1_headers)
    client.get("/invoices", headers=c2_headers)
    client.get("/invoices", headers=a_headers)

    # Checkout debe invalidar producto comprado + listas de facturas de c1 y admin
    cart_id = client.post("/carts", headers=c1_headers).get_json()["cart"]["id"]
    client.post(
        f"/carts/{cart_id}/items",
        json={"product_id": p1["id"], "quantity": 2},
        headers=c1_headers,
    )
    inv_num = client.post(
        f"/carts/{cart_id}/checkout",
        json=valid_checkout_payload,
        headers=c1_headers,
    ).get_json()["invoice"]["invoice_number"]

    p1_after = client.get(f"/products/{p1['id']}", headers=c1_headers)
    assert p1_after.headers["X-Cache"] == "MISS"
    assert p1_after.get_json()["product"]["stock"] == 8

    inv_c1 = client.get("/invoices", headers=c1_headers)
    assert inv_c1.headers["X-Cache"] == "MISS"
    assert len(inv_c1.get_json()["invoices"]) == 1

    # c2 mantiene su propio listado aislado (HIT vacío)
    inv_c2 = client.get("/invoices", headers=c2_headers)
    assert inv_c2.headers["X-Cache"] == "HIT"
    assert len(inv_c2.get_json()["invoices"]) == 0

    # Detalle cacheado con TTL 600 sigue exigiendo permisos (c2 -> 403)
    d1 = client.get(f"/invoices/{inv_num}", headers=c1_headers)
    assert d1.headers["X-Cache"] == "MISS"
    assert fake_redis.ttls[f"invoices:detail:{inv_num}"] == INVOICE_CACHE_TTL

    d2 = client.get(f"/invoices/{inv_num}", headers=c1_headers)
    assert d2.headers["X-Cache"] == "HIT"
    assert client.get(f"/invoices/{inv_num}", headers=c2_headers).status_code == 403

    # Devolución invalida factura y producto afectado
    client.post(f"/invoices/{inv_num}/return", headers=c1_headers)
    assert client.get(f"/products/{p1['id']}", headers=c1_headers).headers["X-Cache"] == "MISS"
    returned_detail = client.get(f"/invoices/{inv_num}", headers=c1_headers)
    assert returned_detail.headers["X-Cache"] == "MISS"
    assert returned_detail.get_json()["invoice"]["status"] == "returned"


def test_api_falls_back_gracefully_when_redis_is_unavailable(
    db_connection, jwt_manager, admin_auth, client_auth, sample_products
):
    broken_app = create_app(
        db_connection=db_connection,
        jwt_manager=jwt_manager,
        cache_manager=CacheManager(client=BrokenRedis()),
        setup_db=False,
    )
    broken_client = broken_app.test_client()

    res_products = broken_client.get("/products", headers=client_auth["headers"])
    assert res_products.status_code == 200
    assert len(res_products.get_json()["products"]) == 2

    res_invoices = broken_client.get("/invoices", headers=admin_auth["headers"])
    assert res_invoices.status_code == 200


def test_deleting_paid_invoice_invalidates_product_cache(
    client, admin_auth, client_auth, sample_products, valid_checkout_payload
):
    p1, _ = sample_products
    a_headers = admin_auth["headers"]
    c_headers = client_auth["headers"]

    # Crear factura pagada que descuenta 3 unidades (stock 10 -> 7)
    inv_num = client.post(
        "/invoices",
        json={
            "user_id": client_auth["user"]["id"],
            "items": [{"product_id": p1["id"], "quantity": 3}],
            **valid_checkout_payload,
        },
        headers=a_headers,
    ).get_json()["invoice"]["invoice_number"]

    # Calentar caché del producto (stock 7)
    assert client.get(f"/products/{p1['id']}", headers=c_headers).headers["X-Cache"] == "MISS"
    assert client.get(f"/products/{p1['id']}", headers=c_headers).headers["X-Cache"] == "HIT"

    # Eliminar la factura pagada restaura el stock e invalida el caché del producto
    assert client.delete(f"/invoices/{inv_num}", headers=a_headers).status_code == 200
    refreshed = client.get(f"/products/{p1['id']}", headers=c_headers)
    assert refreshed.headers["X-Cache"] == "MISS"
    assert refreshed.get_json()["product"]["stock"] == 10
