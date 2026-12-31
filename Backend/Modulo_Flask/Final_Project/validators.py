from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from flask import request

from exceptions import APIError
from models import (
    VALID_CART_STATUSES,
    VALID_INVOICE_STATUSES,
    VALID_PAYMENT_METHODS,
    VALID_USER_ROLES,
)


def required_json(*fields):

    #Validar que el body sea JSON y contenga los campos.
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise APIError("Debe enviar un objeto JSON válido")

    missing = [field for field in fields if data.get(field) is None]
    if missing:
        raise APIError("Faltan campos requeridos", fields=missing)
    return data


def parse_non_empty_string(value, field, min_length=1, max_length=None):
    if not isinstance(value, str) or not value.strip():
        raise APIError(f"{field} debe ser un texto no vacío")

    cleaned = value.strip()
    if len(cleaned) < min_length:
        raise APIError(f"{field} debe tener al menos {min_length} caracteres")
    if max_length is not None and len(cleaned) > max_length:
        raise APIError(f"{field} no puede superar {max_length} caracteres")
    return cleaned


def parse_integer(value, field, minimum=0):
    # En Python bool es subclase de int (True == 1); lo rechazamos explícitamente.
    if isinstance(value, bool):
        raise APIError(
            f"{field} debe ser un número entero mayor o igual a {minimum}"
        )
    try:
        parsed = int(str(value))
        if parsed < minimum:
            raise ValueError
        return parsed
    except (TypeError, ValueError):
        raise APIError(
            f"{field} debe ser un número entero mayor o igual a {minimum}"
        ) from None


def parse_decimal(value, field, minimum=Decimal("0")):
    if isinstance(value, bool):
        raise APIError(f"{field} debe ser un número mayor o igual a {minimum}")
    try:
        # Decimal(str(value)) para evitar errores float.
        parsed = Decimal(str(value))
        if not parsed.is_finite() or parsed < minimum:
            raise InvalidOperation
        return parsed
    except (InvalidOperation, TypeError, ValueError):
        raise APIError(
            f"{field} debe ser un número mayor o igual a {minimum}"
        ) from None


def parse_choice(value, field, allowed_values, allow_none=False):
    if value is None and allow_none:
        return None
    if not isinstance(value, str) or value not in allowed_values:
        raise APIError(
            f"{field} debe ser uno de: {', '.join(allowed_values)}"
        )
    return value


def parse_date(value, field):
    if not isinstance(value, str):
        raise APIError(f"{field} debe tener el formato YYYY-MM-DD")
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        raise APIError(f"{field} debe tener el formato YYYY-MM-DD") from None


def parse_password(value, field="password"):
    if not isinstance(value, str) or len(value) < 4 or len(value) > 128:
        raise APIError(f"{field} debe ser un texto entre 4 y 128 caracteres")
    return value


def parse_optional_description(value, field="description", max_length=255):
    if value is None:
        return None
    if not isinstance(value, str):
        raise APIError(f"{field} debe ser un texto")
    cleaned = value.strip()
    if len(cleaned) > max_length:
        raise APIError(f"{field} no puede superar {max_length} caracteres")
    return cleaned or None


# Validadores de usuarios
def validate_credentials():
    data = required_json("username", "password")
    username = parse_non_empty_string(
        data["username"], "username", min_length=3, max_length=50
    )
    password = parse_password(data["password"])
    return username, password


def validate_admin_user_create():
    username, password = validate_credentials()
    data = request.get_json(silent=True)
    role = parse_choice(data.get("role", "client"), "role", VALID_USER_ROLES)
    return {"username": username, "password": password, "role": role}


def validate_admin_user_update():
    data = required_json()
    updates = {}
    if "username" in data:
        updates["username"] = parse_non_empty_string(
            data["username"], "username", min_length=3, max_length=50
        )
    if "password" in data:
        updates["password"] = parse_password(data["password"])
    if "role" in data:
        updates["role"] = parse_choice(data["role"], "role", VALID_USER_ROLES)

    if not updates:
        raise APIError(
            "Debe enviar al menos un campo para actualizar (username, password o role)"
        )
    return updates


# Validadores de productos
def _parse_product_fields(data):
    fields = {}
    if "name" in data:
        fields["name"] = parse_non_empty_string(data["name"], "name", max_length=100)
    if "description" in data:
        fields["description"] = parse_optional_description(data["description"])
    if "price" in data:
        fields["price"] = parse_decimal(data["price"], "price")
    if "stock" in data:
        fields["stock"] = parse_integer(data["stock"], "stock", minimum=0)
    if "date_of_entry" in data and data["date_of_entry"] is not None:
        fields["date_of_entry"] = parse_date(data["date_of_entry"], "date_of_entry")
    return fields


def validate_product_create():
    data = required_json("name", "price", "stock")
    fields = _parse_product_fields(data)
    fields.setdefault("description", None)
    fields.setdefault("date_of_entry", date.today())
    return fields


def validate_product_update():
    data = required_json()
    if "date_of_entry" in data and data["date_of_entry"] is None:
        raise APIError("date_of_entry debe tener el formato YYYY-MM-DD")

    updates = _parse_product_fields(data)
    if not updates:
        raise APIError(
            "Debe enviar al menos un campo para actualizar "
            "(name, description, price, stock o date_of_entry)"
        )
    return updates


# Validadores de carritos y facturas
def validate_cart_item_add():
    data = required_json("product_id", "quantity")
    return {
        "product_id": parse_integer(data["product_id"], "product_id", minimum=1),
        "quantity": parse_integer(data["quantity"], "quantity", minimum=1),
    }


def validate_cart_item_update():
    data = required_json("quantity")
    return parse_integer(data["quantity"], "quantity", minimum=1)


def validate_billing_address(address):
    if not isinstance(address, dict):
        raise APIError("billing_address debe ser un objeto JSON")

    missing = [f for f in ("street", "city", "zip_code") if address.get(f) is None]
    if missing:
        raise APIError(
            "Faltan campos requeridos en billing_address", fields=missing
        )

    return {
        "billing_street": parse_non_empty_string(
            address["street"], "billing_address.street", max_length=255
        ),
        "billing_city": parse_non_empty_string(
            address["city"], "billing_address.city", max_length=100
        ),
        "billing_zip_code": parse_non_empty_string(
            address["zip_code"], "billing_address.zip_code", max_length=20
        ),
    }


def validate_payment(payment):
    if not isinstance(payment, dict):
        raise APIError("payment debe ser un objeto JSON")

    missing = [
        f for f in ("method", "reference", "holder_name") if payment.get(f) is None
    ]
    if missing:
        raise APIError("Faltan campos requeridos en payment", fields=missing)

    return {
        "payment_method": parse_choice(
            payment["method"], "payment.method", VALID_PAYMENT_METHODS
        ),
        "payment_reference": parse_non_empty_string(
            payment["reference"], "payment.reference", max_length=100
        ),
        "payment_holder_name": parse_non_empty_string(
            payment["holder_name"], "payment.holder_name", max_length=100
        ),
    }


def validate_checkout():
    data = required_json("billing_address", "payment")
    return {
        **validate_billing_address(data["billing_address"]),
        **validate_payment(data["payment"]),
    }


def validate_invoice_items(items):
    if not isinstance(items, list) or not items:
        raise APIError("Debe enviar al menos un producto en items")

    # Si un product_id viene repetido, se agrupan las cantidades en una sola línea.
    grouped = {}
    for position, item in enumerate(items):
        if not isinstance(item, dict):
            raise APIError("Ítem de factura inválido", position=position)
        product_id = parse_integer(item.get("product_id"), "product_id", minimum=1)
        quantity = parse_integer(item.get("quantity"), "quantity", minimum=1)
        grouped[product_id] = grouped.get(product_id, 0) + quantity

    return [
        {"product_id": pid, "quantity": grouped[pid]} for pid in sorted(grouped)
    ]


def validate_admin_invoice_create():
    data = required_json("user_id", "items", "billing_address", "payment")
    payload = {
        "user_id": parse_integer(data["user_id"], "user_id", minimum=1),
        "items": validate_invoice_items(data["items"]),
        **validate_billing_address(data["billing_address"]),
        **validate_payment(data["payment"]),
    }
    if data.get("invoice_number") is not None:
        payload["invoice_number"] = parse_non_empty_string(
            data["invoice_number"], "invoice_number", min_length=3, max_length=30
        )
    return payload


def validate_admin_invoice_update():
    data = required_json()
    updates = {}
    if "billing_address" in data:
        updates.update(validate_billing_address(data["billing_address"]))
    if "payment" in data:
        updates.update(validate_payment(data["payment"]))

    if not updates:
        raise APIError(
            "Debe enviar billing_address y/o payment para actualizar la factura"
        )
    return updates


def validate_cart_status_filter(status):
    return parse_choice(status, "status", VALID_CART_STATUSES, allow_none=True)


def validate_invoice_status_filter(status):
    return parse_choice(status, "status", VALID_INVOICE_STATUSES, allow_none=True)


def serialize(value):
    #Convertir a date/datetime a string para serialización JSON.
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: serialize(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [serialize(item) for item in value]
    return value
