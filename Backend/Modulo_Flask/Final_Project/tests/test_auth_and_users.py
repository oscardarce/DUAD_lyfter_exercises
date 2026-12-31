"""Tests unitarios y de endpoints para JWT, autenticación y CRUD de usuarios."""

import pytest
from sqlalchemy import select

from jwt_manager import JWT_Manager
from models import User
from seed_admin import seed_admin


def test_healthcheck(client):
    res = client.get("/")
    assert res.status_code == 200
    assert res.get_json() == {"status": "ok", "service": "pet-ecommerce-api"}


def test_jwt_manager_encode_decode_and_rejects_expired_or_missing_keys(
    rsa_keys, tmp_path
):
    priv, pub = rsa_keys
    manager = JWT_Manager(priv, pub, token_duration_minutes=5)

    token = manager.encode({"id": 1, "username": "oscar", "role": "client"})
    decoded = manager.decode(token)
    assert decoded["id"] == 1
    assert decoded["role"] == "client"

    # Token manipulado o mal formado debe ser rechazado.
    assert manager.decode(token + "tampered") is None

    # Token expirado inmediatamente (-1 minuto) debe ser rechazado.
    expired_manager = JWT_Manager(priv, pub, token_duration_minutes=-1)
    expired_token = expired_manager.encode({"id": 1, "role": "client"})
    assert manager.decode(expired_token) is None

    # Llaves inexistentes deben lanzar FileNotFoundError descriptivo.
    with pytest.raises(FileNotFoundError, match="generate_keys.py"):
        JWT_Manager(tmp_path / "missing_priv.pem", tmp_path / "missing_pub.pem")


def test_register_creates_client_with_hashed_password(client, db_connection):
    res = client.post(
        "/register", json={"username": "nuevo_cliente", "password": "secret123"}
    )
    assert res.status_code == 201
    body = res.get_json()
    assert body["message"] == "Usuario registrado correctamente"
    assert body["user"]["role"] == "client"
    assert "password" not in body["user"]
    assert body["token"]

    # Comprueba que en la base de datos la contraseña está hasheada.
    with db_connection.Session() as session:
        stored = session.scalar(
            select(User).where(User.username == "nuevo_cliente")
        )
        assert stored.password != "secret123"
        assert stored.password.startswith(("scrypt:", "pbkdf2:"))


def test_register_error_cases(client):
    # JSON ausente o inválido
    res = client.post("/register", data="no-es-json", content_type="text/plain")
    assert res.status_code == 400
    assert res.get_json()["error"] == "Debe enviar un objeto JSON válido"

    # Campos faltantes
    res = client.post("/register", json={"username": "oscar"})
    assert res.status_code == 400
    assert res.get_json()["error"] == "Faltan campos requeridos"
    assert "password" in res.get_json()["fields"]

    # Contraseña muy corta
    res = client.post("/register", json={"username": "oscar", "password": "12"})
    assert res.status_code == 400
    assert "4 y 128 caracteres" in res.get_json()["error"]

    # Username duplicado
    assert (
        client.post(
            "/register", json={"username": "duplicado", "password": "pass123"}
        ).status_code
        == 201
    )
    res = client.post(
        "/register", json={"username": "duplicado", "password": "pass123"}
    )
    assert res.status_code == 409
    assert res.get_json()["error"] == "El nombre de usuario ya existe"


def test_login_success_and_invalid_credentials(client, admin_auth):
    res = client.post(
        "/login", json={"username": "admin", "password": "admin123"}
    )
    assert res.status_code == 200
    assert res.get_json()["user"]["role"] == "admin"
    assert res.get_json()["token"]

    bad_pass = client.post(
        "/login", json={"username": "admin", "password": "incorrecta"}
    )
    assert bad_pass.status_code == 401
    assert bad_pass.get_json()["error"] == "Credenciales incorrectas"

    missing_user = client.post(
        "/login", json={"username": "noexiste", "password": "pass123"}
    )
    assert missing_user.status_code == 401
    assert missing_user.get_json()["error"] == "Credenciales incorrectas"


def test_me_requires_valid_token(client, client_auth):
    no_header = client.get("/me")
    assert no_header.status_code == 401
    assert no_header.get_json()["error"] == "Se requiere un token de autenticación"

    bad_token = client.get(
        "/me", headers={"Authorization": "Bearer token.invalido.aqui"}
    )
    assert bad_token.status_code == 401
    assert bad_token.get_json()["error"] == "El token es inválido o ha expirado"

    ok = client.get("/me", headers=client_auth["headers"])
    assert ok.status_code == 200
    assert ok.get_json()["user"]["username"] == "cliente1"


def test_seed_admin_is_idempotent(db_connection):
    admin1, created1 = seed_admin("rootadmin", "root123", db_connection=db_connection)
    admin2, created2 = seed_admin("rootadmin", "root123", db_connection=db_connection)

    assert created1 is True
    assert created2 is False
    assert admin1["id"] == admin2["id"]
    assert admin1["role"] == "admin"


def test_client_cannot_access_admin_user_endpoints(
    client, admin_auth, client_auth
):
    headers = client_auth["headers"]
    admin_id = admin_auth["user"]["id"]

    responses = [
        client.get("/users", headers=headers),
        client.get(f"/users/{admin_id}", headers=headers),
        client.post(
            "/users",
            json={"username": "otro", "password": "pass123", "role": "admin"},
            headers=headers,
        ),
        client.put(
            f"/users/{admin_id}", json={"role": "client"}, headers=headers
        ),
        client.delete(f"/users/{admin_id}", headers=headers),
    ]
    for res in responses:
        assert res.status_code == 403
        assert (
            res.get_json()["error"]
            == "No tiene permisos para realizar esta operación"
        )


def test_admin_users_crud_and_integrity_protections(
    client, admin_auth, client_auth
):
    headers = admin_auth["headers"]

    # Listar y consultar por ID
    list_res = client.get("/users", headers=headers)
    assert list_res.status_code == 200
    assert len(list_res.get_json()["users"]) == 2

    missing = client.get("/users/9999", headers=headers)
    assert missing.status_code == 404
    assert missing.get_json()["error"] == "Usuario no encontrado"

    # Crear usuario con rol inválido -> 400
    bad_role = client.post(
        "/users",
        json={"username": "maria", "password": "pass123", "role": "superadmin"},
        headers=headers,
    )
    assert bad_role.status_code == 400
    assert "role debe ser uno de" in bad_role.get_json()["error"]

    # Crear admin válido -> 201
    created = client.post(
        "/users",
        json={"username": "maria", "password": "pass123", "role": "admin"},
        headers=headers,
    )
    assert created.status_code == 201
    maria_id = created.get_json()["user"]["id"]

    # Actualizar sin campos -> 400
    empty_update = client.put(f"/users/{maria_id}", json={}, headers=headers)
    assert empty_update.status_code == 400

    # Actualizar rol y contraseña -> login con nueva contraseña funciona
    updated = client.put(
        f"/users/{maria_id}",
        json={"role": "client", "password": "nuevaPassword"},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.get_json()["user"]["role"] == "client"
    assert (
        client.post(
            "/login", json={"username": "maria", "password": "nuevaPassword"}
        ).status_code
        == 200
    )

    # Admin no puede eliminarse a sí mismo -> 400
    self_delete = client.delete(
        f"/users/{admin_auth['user']['id']}", headers=headers
    )
    assert self_delete.status_code == 400
    assert (
        self_delete.get_json()["error"]
        == "No puede eliminar su propia cuenta de administrador"
    )

    # Usuario con carrito asociado no puede eliminarse (RESTRICT) -> 409
    assert client.post("/carts", headers=client_auth["headers"]).status_code == 201
    in_use = client.delete(
        f"/users/{client_auth['user']['id']}", headers=headers
    )
    assert in_use.status_code == 409
    assert "carritos o facturas asociadas" in in_use.get_json()["error"]

    # Usuario sin relaciones sí se elimina -> 200, repetir -> 404
    deleted = client.delete(f"/users/{maria_id}", headers=headers)
    assert deleted.status_code == 200
    assert deleted.get_json()["id"] == maria_id

    repeat = client.delete(f"/users/{maria_id}", headers=headers)
    assert repeat.status_code == 404
    assert repeat.get_json()["error"] == "Usuario no encontrado"


def test_admin_cannot_remove_own_admin_role(client, admin_auth):
    admin_id = admin_auth["user"]["id"]
    headers = admin_auth["headers"]

    # Un admin no puede degradarse a sí mismo a 'client'
    res = client.put(
        f"/users/{admin_id}", json={"role": "client"}, headers=headers
    )
    assert res.status_code == 400
    assert res.get_json()["error"] == "No puede cambiar su propio rol de administrador"

    # Pero sí puede actualizar su propia contraseña sin perder el rol
    upd = client.put(
        f"/users/{admin_id}", json={"password": "newAdminPass"}, headers=headers
    )
    assert upd.status_code == 200
    assert upd.get_json()["user"]["role"] == "admin"
    assert (
        client.post(
            "/login", json={"username": "admin", "password": "newAdminPass"}
        ).status_code
        == 200
    )
