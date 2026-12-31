"""
Fixtures compartidas de pytest.

Cada test recibe una base SQLite en memoria y un FakeRedis limpios, de modo que
la suite es rápida, determinística y nunca toca PostgreSQL (final_project) ni
las llaves reales en keys/.
"""

import sys
from pathlib import Path

import pytest

PROJECT_DIR = Path(__file__).resolve().parent.parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from cache import CacheManager  # noqa: E402
from db_connection import DbConnection  # noqa: E402
from generate_keys import generate_keys  # noqa: E402
from jwt_manager import JWT_Manager  # noqa: E402
from main import create_app  # noqa: E402
from seed_admin import seed_admin  # noqa: E402


class FakeRedis:
    """Simulador mínimo de Redis en memoria para probar hits, misses, TTL e invalidación."""

    def __init__(self):
        self.store = {}
        self.ttls = {}

    def set(self, key, value):
        self.store[key] = value.encode("utf-8") if isinstance(value, str) else value
        self.ttls[key] = None

    def setex(self, key, ttl, value):
        self.set(key, value)
        self.ttls[key] = ttl

    def get(self, key):
        return self.store.get(key)

    def delete(self, *keys):
        removed = 0
        for key in keys:
            if key in self.store:
                del self.store[key]
                self.ttls.pop(key, None)
                removed += 1
        return removed


@pytest.fixture(scope="session")
def rsa_keys(tmp_path_factory):
    keys_dir = tmp_path_factory.mktemp("jwt_keys")
    return generate_keys(
        keys_dir / "private_key.pem",
        keys_dir / "public_key.pem",
    )


@pytest.fixture(scope="session")
def jwt_manager(rsa_keys):
    priv, pub = rsa_keys
    return JWT_Manager(priv, pub)


@pytest.fixture()
def db_connection():
    conn = DbConnection(database_url="sqlite:///:memory:")
    conn.setup_database()
    yield conn
    conn.engine.dispose()


@pytest.fixture()
def fake_redis():
    return FakeRedis()


@pytest.fixture()
def cache_manager(fake_redis):
    return CacheManager(client=fake_redis)


@pytest.fixture()
def app(db_connection, jwt_manager, cache_manager):
    flask_app = create_app(
        db_connection=db_connection,
        jwt_manager=jwt_manager,
        cache_manager=cache_manager,
        setup_db=False,
    )
    flask_app.config["TESTING"] = True
    return flask_app


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def admin_auth(client, db_connection):
    user, _ = seed_admin("admin", "admin123", db_connection=db_connection)
    res = client.post("/login", json={"username": "admin", "password": "admin123"})
    token = res.get_json()["token"]
    return {
        "user": user,
        "token": token,
        "headers": {"Authorization": f"Bearer {token}"},
    }


@pytest.fixture()
def client_auth(client):
    res = client.post(
        "/register", json={"username": "cliente1", "password": "pass123"}
    )
    body = res.get_json()
    return {
        "user": body["user"],
        "token": body["token"],
        "headers": {"Authorization": f"Bearer {body['token']}"},
    }


@pytest.fixture()
def other_client_auth(client):
    res = client.post(
        "/register", json={"username": "cliente2", "password": "pass123"}
    )
    body = res.get_json()
    return {
        "user": body["user"],
        "token": body["token"],
        "headers": {"Authorization": f"Bearer {body['token']}"},
    }


@pytest.fixture()
def sample_products(client, admin_auth):
    p1 = client.post(
        "/products",
        json={
            "name": "Alimento seco perro adulto 15kg",
            "description": "Receta pollo y arroz",
            "price": "20000.00",
            "stock": 10,
            "date_of_entry": "2026-12-01",
        },
        headers=admin_auth["headers"],
    ).get_json()["product"]

    p2 = client.post(
        "/products",
        json={
            "name": "Arena sanitaria gato 4kg",
            "price": "5000.00",
            "stock": 4,
        },
        headers=admin_auth["headers"],
    ).get_json()["product"]

    return p1, p2


@pytest.fixture()
def valid_checkout_payload():
    return {
        "billing_address": {
            "street": "Avenida Central 123",
            "city": "San José",
            "zip_code": "10101",
        },
        "payment": {
            "method": "sinpe",
            "reference": "SINPE-20261226-001",
            "holder_name": "Cliente Uno",
        },
    }
