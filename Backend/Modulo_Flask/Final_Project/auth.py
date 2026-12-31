"""
Autenticación, autorización por roles y helpers de acceso a recursos.

Verifica el header Authorization: Bearer <token>, valida firma/expiración y
controla tanto el rol ('admin'/'client') como la propiedad de los recursos.
"""

from functools import wraps

from flask import current_app, g, request

from exceptions import APIError
from models import VALID_USER_ROLES
from validators import parse_integer


def require_auth(*allowed_roles):
    #Exige un Bearer JWT válido y (opcionalmente) restringe por rol.

    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            authorization = request.headers.get("Authorization", "")
            if not authorization.startswith("Bearer "):
                raise APIError("Se requiere un token de autenticación", 401)

            token = authorization.removeprefix("Bearer ").strip()
            if not token:
                raise APIError("Se requiere un token de autenticación", 401)

            jwt_manager = current_app.config["SERVICES"]["jwt_manager"]
            decoded = jwt_manager.decode(token)
            if not decoded:
                raise APIError("El token es inválido o ha expirado", 401)

            user_id = decoded.get("id")
            username = decoded.get("username")
            role = decoded.get("role")

            if (
                not isinstance(user_id, int)
                or isinstance(user_id, bool)
                or role not in VALID_USER_ROLES
            ):
                raise APIError("El token es inválido", 401)

            if allowed_roles and role not in allowed_roles:
                raise APIError(
                    "No tiene permisos para realizar esta operación", 403
                )

            g.identity = {"id": user_id, "username": username, "role": role}
            return view(*args, **kwargs)

        return wrapper

    return decorator


def assert_owner_or_admin(resource, not_found_message, forbidden_message):

    #Verificación existencia del recurso y que un cliente solo acceda a lo suyo.
    if not resource:
        raise APIError(not_found_message, 404)
    if (
        g.identity["role"] == "client"
        and g.identity["id"] != resource["user_id"]
    ):
        raise APIError(forbidden_message, 403)


def resolve_user_filter():
    #Un cliente siempre filtra por su propio ID; el admin puede usar ?user_id=."""
    if g.identity["role"] == "client":
        return g.identity["id"]

    raw_user_id = request.args.get("user_id")
    if raw_user_id is None:
        return None
    return parse_integer(raw_user_id, "user_id", minimum=1)
