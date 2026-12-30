"""
Manager de carritos de compra (capa de negocio y persistencia vía ORM).
"""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from exceptions import (
    CartItemNotFoundError,
    CartNotFoundError,
    CartNotOpenError,
    InsufficientStockError,
    ProductNotFoundError,
    UserNotFoundError,
)
from models import Cart, CartItem, Product, User


class CartManager:
    def __init__(self, session_factory):
        self.Session = session_factory

    @staticmethod
    def _to_dict(cart):
        items = []
        estimated_total = Decimal("0.00")

        for item in sorted(cart.items, key=lambda entry: entry.product_id):
            subtotal = item.product.price * item.quantity
            estimated_total += subtotal
            items.append(
                {
                    "id": item.id,
                    "product_id": item.product_id,
                    "product_name": item.product.name,
                    "unit_price": item.product.price,
                    "available_stock": item.product.stock,
                    "quantity": item.quantity,
                    "subtotal": subtotal,
                }
            )

        return {
            "id": cart.id,
            "user_id": cart.user_id,
            "status": cart.status,
            "created_at": cart.created_at,
            "updated_at": cart.updated_at,
            "items": items,
            "estimated_total": estimated_total,
        }

    @staticmethod
    def _cart_query():
        # selectinload precarga los ítems y sus productos evitando consultas N+1.
        return select(Cart).options(
            selectinload(Cart.items).selectinload(CartItem.product)
        )

    @staticmethod
    def _get_open_cart(session, cart_id):
        cart = session.get(Cart, cart_id)
        if not cart:
            raise CartNotFoundError(cart_id)
        if cart.status != "open":
            raise CartNotOpenError(cart_id)
        return cart

    @staticmethod
    def _get_cart_item(session, cart_id, product_id):
        return session.scalar(
            select(CartItem).where(
                CartItem.cart_id == cart_id,
                CartItem.product_id == product_id,
            )
        )

    def create_cart(self, user_id):
        with self.Session.begin() as session:
            if not session.get(User, user_id):
                raise UserNotFoundError(user_id)

            cart = Cart(user_id=user_id, status="open")
            session.add(cart)
            session.flush()
            cart_id = cart.id

        return self.get_cart_by_id(cart_id)

    def get_carts(self, user_id=None, status=None):
        stmt = self._cart_query().order_by(Cart.updated_at.desc(), Cart.id.desc())
        if user_id is not None:
            stmt = stmt.where(Cart.user_id == user_id)
        if status is not None:
            stmt = stmt.where(Cart.status == status)

        with self.Session() as session:
            return [self._to_dict(cart) for cart in session.scalars(stmt).all()]

    def get_cart_by_id(self, cart_id):
        stmt = self._cart_query().where(Cart.id == cart_id)
        with self.Session() as session:
            cart = session.scalar(stmt)
            return self._to_dict(cart) if cart else None

    def add_item(self, cart_id, product_id, quantity):
        with self.Session.begin() as session:
            self._get_open_cart(session, cart_id)

            product = session.get(Product, product_id)
            if not product:
                raise ProductNotFoundError(product_id)

            existing = self._get_cart_item(session, cart_id, product_id)
            new_quantity = existing.quantity + quantity if existing else quantity
            if product.stock < new_quantity:
                raise InsufficientStockError(product_id, new_quantity, product.stock)

            if existing:
                existing.quantity = new_quantity
            else:
                session.add(
                    CartItem(cart_id=cart_id, product_id=product_id, quantity=quantity)
                )
            session.flush()

        return self.get_cart_by_id(cart_id)

    def update_item_quantity(self, cart_id, product_id, quantity):
        with self.Session.begin() as session:
            self._get_open_cart(session, cart_id)

            item = self._get_cart_item(session, cart_id, product_id)
            if not item:
                raise CartItemNotFoundError(cart_id, product_id)

            product = session.get(Product, product_id)
            if product.stock < quantity:
                raise InsufficientStockError(product_id, quantity, product.stock)

            item.quantity = quantity
            session.flush()

        return self.get_cart_by_id(cart_id)

    def remove_item(self, cart_id, product_id):
        with self.Session.begin() as session:
            self._get_open_cart(session, cart_id)

            item = self._get_cart_item(session, cart_id, product_id)
            if not item:
                raise CartItemNotFoundError(cart_id, product_id)

            session.delete(item)
            session.flush()

        return self.get_cart_by_id(cart_id)

    def delete_cart(self, cart_id):
        with self.Session.begin() as session:
            cart = self._get_open_cart(session, cart_id)
            deleted_id = cart.id
            session.delete(cart)
        return deleted_id
