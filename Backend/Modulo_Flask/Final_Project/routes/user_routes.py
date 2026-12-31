# Rutas CRUD de administración de usuarios (/users).

# Todos los endpoints de este módulo requieren rol 'admin' para cumplir con la
# separación de permisos (los clientes consultan su propio perfil en GET /me).

from flask import g, jsonify

from auth import require_auth
from exceptions import APIError
from validators import (
    serialize,
    validate_admin_user_create,
    validate_admin_user_update,
)


def register_user_routes(app, services):
    user_manager = services["user_manager"]

    @app.get("/users")
    @require_auth("admin")
    def get_users():
        users = user_manager.get_all_users()
        return jsonify(users=serialize(users)), 200

    @app.get("/users/<int:user_id>")
    @require_auth("admin")
    def get_user_by_id(user_id):
        user = user_manager.get_user_by_id(user_id)
        if not user:
            raise APIError("Usuario no encontrado", 404)
        return jsonify(user=serialize(user)), 200

    @app.post("/users")
    @require_auth("admin")
    def create_user():
        payload = validate_admin_user_create()
        user = user_manager.create_user(**payload)
        return (
            jsonify(
                message="Usuario creado correctamente",
                user=serialize(user),
            ),
            201,
        )

    @app.put("/users/<int:user_id>")
    @require_auth("admin")
    def update_user(user_id):
        updates = validate_admin_user_update()
        # Evita que un administrador se quite su propio rol y deje el sistema sin acceso.
        if g.identity["id"] == user_id and updates.get("role") == "client":
            raise APIError(
                "No puede cambiar su propio rol de administrador", 400
            )

        user = user_manager.update_user(user_id, **updates)
        if not user:
            raise APIError("Usuario no encontrado", 404)
        return (
            jsonify(
                message="Usuario actualizado correctamente",
                user=serialize(user),
            ),
            200,
        )

    @app.delete("/users/<int:user_id>")
    @require_auth("admin")
    def delete_user(user_id):
        # Evita que un administrador se elimine a sí mismo y deje el sistema sin acceso.
        if g.identity["id"] == user_id:
            raise APIError(
                "No puede eliminar su propia cuenta de administrador", 400
            )

        deleted_id = user_manager.delete_user(user_id)
        if deleted_id is None:
            raise APIError("Usuario no encontrado", 404)
        return (
            jsonify(
                message="Usuario eliminado correctamente",
                id=deleted_id,
            ),
            200,
        )
