from datetime import datetime, timezone
from decimal import Decimal
import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from exceptions import (
    CartNotFoundError,
    CartNotOpenError,
    EmptyCartError,
    InsufficientStockError,
    InvoiceAlreadyReturnedError,
    InvoiceDuplicateNumberError,
    InvoiceNotFoundError,
    ProductNotFoundError,
    UserNotFoundError,
)
from models import Cart, CartItem, Invoice, InvoiceItem, Product, User


ALLOWED_UPDATE_FIELDS = {
    "billing_street",
    "billing_city",
    "billing_zip_code",
    "payment_method",
    "payment_reference",
    "payment_holder_name",
}


class InvoiceManager:
    def __init__(self, session_factory):
        self.Session = session_factory

    @staticmethod
    def _generate_invoice_number():
        date_part = datetime.now(timezone.utc).strftime("%Y%m%d")
        return f"FAC-{date_part}-{uuid.uuid4().hex[:8].upper()}"

    @staticmethod
    def _to_dict(invoice):
        return {
            "id": invoice.id,
            "invoice_number": invoice.invoice_number,
            "user_id": invoice.user_id,
            "cart_id": invoice.cart_id,
            "status": invoice.status,
            "total": invoice.total,
            "billing_address": {
                "street": invoice.billing_street,
                "city": invoice.billing_city,
                "zip_code": invoice.billing_zip_code,
            },
            "payment": {
                "method": invoice.payment_method,
                "reference": invoice.payment_reference,
                "holder_name": invoice.payment_holder_name,
            },
            "created_at": invoice.created_at,
            "returned_at": invoice.returned_at,
            "items": [
                {
                    "id": item.id,
                    "product_id": item.product_id,
                    "product_name": item.product_name,
                    "unit_price": item.unit_price,
                    "quantity": item.quantity,
                    "subtotal": item.subtotal,
                }
                for item in sorted(invoice.items, key=lambda entry: entry.id)
            ],
        }

    @staticmethod
    def _invoice_query():
        return select(Invoice).options(selectinload(Invoice.items))

    @staticmethod
    def _build_invoice(invoice_number, user_id, cart_id, details):
        return Invoice(
            invoice_number=invoice_number,
            user_id=user_id,
            cart_id=cart_id,
            status="paid",
            total=Decimal("0.00"),
            **details,
        )

    @staticmethod
    def _deduct_stock_and_add_items(session, invoice, requested_items):
        """Valida y descuenta stock bloqueando productos en orden ascendente de ID."""
        total = Decimal("0.00")

        for entry in sorted(requested_items, key=lambda item: item["product_id"]):
            product_id = entry["product_id"]
            quantity = entry["quantity"]

            product = session.scalar(
                select(Product).where(Product.id == product_id).with_for_update()
            )
            if not product:
                raise ProductNotFoundError(product_id)
            if product.stock < quantity:
                raise InsufficientStockError(product_id, quantity, product.stock)

            subtotal = product.price * quantity
            total += subtotal
            invoice.items.append(
                InvoiceItem(
                    product=product,
                    product_name=product.name,
                    unit_price=product.price,
                    quantity=quantity,
                    subtotal=subtotal,
                )
            )
            product.stock -= quantity

        invoice.total = total

    def checkout_cart(self, cart_id, **billing_and_payment):
        with self.Session.begin() as session:
            # Bloquea el carrito para evitar doble checkout concurrente.
            cart = session.scalar(
                select(Cart).where(Cart.id == cart_id).with_for_update()
            )
            if not cart:
                raise CartNotFoundError(cart_id)
            if cart.status != "open":
                raise CartNotOpenError(cart_id)

            cart_items = session.scalars(
                select(CartItem)
                .where(CartItem.cart_id == cart_id)
                .order_by(CartItem.product_id)
            ).all()
            if not cart_items:
                raise EmptyCartError(cart_id)

            invoice = self._build_invoice(
                self._generate_invoice_number(),
                cart.user_id,
                cart.id,
                billing_and_payment,
            )
            session.add(invoice)

            requested = [
                {"product_id": item.product_id, "quantity": item.quantity}
                for item in cart_items
            ]
            self._deduct_stock_and_add_items(session, invoice, requested)

            cart.status = "completed"
            session.flush()
            result = self._to_dict(invoice)
        return result

    def create_invoice(
        self, user_id, items, invoice_number=None, **billing_and_payment
    ):
        number = invoice_number or self._generate_invoice_number()
        try:
            with self.Session.begin() as session:
                if not session.get(User, user_id):
                    raise UserNotFoundError(user_id)

                invoice = self._build_invoice(
                    number, user_id, None, billing_and_payment
                )
                session.add(invoice)
                self._deduct_stock_and_add_items(session, invoice, items)
                session.flush()
                result = self._to_dict(invoice)
            return result
        except IntegrityError as error:
            raise InvoiceDuplicateNumberError(number) from error

    def get_invoices(self, user_id=None, status=None):
        stmt = self._invoice_query().order_by(
            Invoice.created_at.desc(), Invoice.id.desc()
        )
        if user_id is not None:
            stmt = stmt.where(Invoice.user_id == user_id)
        if status is not None:
            stmt = stmt.where(Invoice.status == status)

        with self.Session() as session:
            return [self._to_dict(inv) for inv in session.scalars(stmt).all()]

    def get_invoice_by_number(self, invoice_number):
        stmt = self._invoice_query().where(
            Invoice.invoice_number == invoice_number
        )
        with self.Session() as session:
            invoice = session.scalar(stmt)
            return self._to_dict(invoice) if invoice else None

    @staticmethod
    def _restore_stock_for_items(session, items):
        """Restaura el stock de los productos bloqueando en orden ascendente de ID."""
        restored_product_ids = []
        for item in sorted(items, key=lambda entry: entry.product_id):
            product = session.scalar(
                select(Product)
                .where(Product.id == item.product_id)
                .with_for_update()
            )
            if product:
                product.stock += item.quantity
                restored_product_ids.append(product.id)
        return restored_product_ids

    def return_invoice(self, invoice_number):
        """Marca la factura como devuelta y restaura el stock en una sola transacción."""
        with self.Session.begin() as session:
            invoice = session.scalar(
                self._invoice_query()
                .where(Invoice.invoice_number == invoice_number)
                .with_for_update()
            )
            if not invoice:
                raise InvoiceNotFoundError(invoice_number)
            if invoice.status == "returned":
                raise InvoiceAlreadyReturnedError(invoice_number)

            self._restore_stock_for_items(session, invoice.items)

            invoice.status = "returned"
            invoice.returned_at = datetime.now(timezone.utc)
            session.flush()
            result = self._to_dict(invoice)
        return result

    def update_invoice(self, invoice_number, **updates):
        with self.Session.begin() as session:
            invoice = session.scalar(
                self._invoice_query().where(
                    Invoice.invoice_number == invoice_number
                )
            )
            if not invoice:
                return None

            for field, value in updates.items():
                if field in ALLOWED_UPDATE_FIELDS:
                    setattr(invoice, field, value)
            session.flush()
            result = self._to_dict(invoice)
        return result

    def delete_invoice(self, invoice_number):
        with self.Session.begin() as session:
            invoice = session.scalar(
                self._invoice_query()
                .where(Invoice.invoice_number == invoice_number)
                .with_for_update()
            )
            if not invoice:
                return None

            restored_product_ids = []
            # Si la factura sigue pagada (no devuelta), se restaura el stock antes de eliminarla.
            if invoice.status == "paid":
                restored_product_ids = self._restore_stock_for_items(
                    session, invoice.items
                )

            deleted = {
                "invoice_number": invoice.invoice_number,
                "user_id": invoice.user_id,
                "restored_product_ids": restored_product_ids,
            }
            session.delete(invoice)
        return deleted
