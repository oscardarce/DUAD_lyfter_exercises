

class AppError(Exception):
    #Clase base para errores controlados con mensaje, código HTTP y detalles."""

    def __init__(self, message, status=400, **details):
        super().__init__(message)
        self.message = message
        self.status = status
        self.details = details


class APIError(AppError):
    """Error de la capa HTTP (validación de entrada, autenticación, permisos)."""


class DomainError(AppError):
    """Error de reglas de negocio lanzado por los managers."""


class DuplicateUsernameError(DomainError):
    def __init__(self):
        super().__init__("El nombre de usuario ya existe", status=409)


class UserNotFoundError(DomainError):
    def __init__(self, user_id=None):
        super().__init__("Usuario no encontrado", status=404, user_id=user_id)
        self.user_id = user_id


class UserInUseError(DomainError):
    def __init__(self):
        super().__init__(
            "El usuario no puede eliminarse porque tiene carritos o facturas asociadas",
            status=409,
        )


class ProductNotFoundError(DomainError):
    def __init__(self, product_id):
        super().__init__(
            "Producto no encontrado", status=404, product_id=product_id
        )
        self.product_id = product_id


class ProductInUseError(DomainError):
    def __init__(self):
        super().__init__(
            "El producto no puede eliminarse porque aparece en una factura",
            status=409,
        )


class InsufficientStockError(DomainError):
    def __init__(self, product_id, requested, available):
        super().__init__(
            "Inventario insuficiente",
            status=409,
            product_id=product_id,
            requested=requested,
            available=available,
        )
        self.product_id = product_id
        self.requested = requested
        self.available = available


class CartNotFoundError(DomainError):
    def __init__(self, cart_id):
        super().__init__("Carrito no encontrado", status=404, cart_id=cart_id)
        self.cart_id = cart_id


class CartNotOpenError(DomainError):
    def __init__(self, cart_id):
        super().__init__(
            "El carrito ya fue finalizado y no puede modificarse",
            status=409,
            cart_id=cart_id,
        )
        self.cart_id = cart_id


class EmptyCartError(DomainError):
    def __init__(self, cart_id):
        super().__init__(
            "El carrito está vacío y no puede convertirse en venta",
            status=400,
            cart_id=cart_id,
        )
        self.cart_id = cart_id


class CartItemNotFoundError(DomainError):
    def __init__(self, cart_id, product_id):
        super().__init__(
            "El producto no se encuentra en el carrito",
            status=404,
            cart_id=cart_id,
            product_id=product_id,
        )
        self.cart_id = cart_id
        self.product_id = product_id


class InvoiceNotFoundError(DomainError):
    def __init__(self, identifier):
        super().__init__(
            "Factura no encontrada", status=404, invoice=identifier
        )
        self.identifier = identifier


class InvoiceAlreadyReturnedError(DomainError):
    def __init__(self, invoice_number):
        super().__init__(
            "La factura ya fue devuelta anteriormente",
            status=409,
            invoice_number=invoice_number,
        )
        self.invoice_number = invoice_number


class InvoiceDuplicateNumberError(DomainError):
    def __init__(self, invoice_number):
        super().__init__(
            "Ya existe una factura con ese número",
            status=409,
            invoice_number=invoice_number,
        )
        self.invoice_number = invoice_number
