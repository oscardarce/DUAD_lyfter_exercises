"""
Rutas del módulo de autenticación (/register, /login, /me).
"""

from flask import g, jsonify

from auth import require_auth
from exceptions import APIError
from validators import serialize, validate_credentials


def _issue_token(jwt_manager, user):
    token = jwt_manager.encode(
        {"id": user["id"], "username": user["username"], "role": user["role"]}
    )
    if not token:
        raise APIError("No se pudo generar el token de autenticación", 500)
    return token


def register_auth_routes(app, services):
    user_manager = services["user_manager"]
    jwt_manager = services["jwt_manager"]

    @app.post("/register")
    def register():
        username, password = validate_credentials()
        # El registro público siempre crea clientes; los admins se crean vía
        # seed_admin.py o por otro admin en POST /users.
        user = user_manager.create_user(username, password, role="client")
        return (
            jsonify(
                message="Usuario registrado correctamente",
                user=serialize(user),
                token=_issue_token(jwt_manager, user),
            ),
            201,
        )

    @app.post("/login")
    def login():
        username, password = validate_credentials()
        user = user_manager.authenticate(username, password)
        if not user:
            raise APIError("Credenciales incorrectas", 401)
        return (
            jsonify(
                user=serialize(user),
                token=_issue_token(jwt_manager, user),
            ),
            200,
        )

    @app.get("/me")
    @require_auth("admin", "client")
    def me():
        user = user_manager.get_user_by_id(g.identity["id"])
        if not user:
            raise APIError("Cuenta no encontrada", 404)
        return jsonify(user=serialize(user)), 200
