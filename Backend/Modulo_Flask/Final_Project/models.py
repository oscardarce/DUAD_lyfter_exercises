from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


VALID_USER_ROLES = ("admin", "client")
VALID_CART_STATUSES = ("open", "completed")
VALID_INVOICE_STATUSES = ("paid", "returned")
VALID_PAYMENT_METHODS = ("sinpe", "card", "transfer")


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('admin', 'client')", name="ck_users_role"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(
        String(50), unique=True, nullable=False
    )
    # 255 caracteres para almacenar hashes de werkzeug.security (ej. scrypt).
    password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(
        String(20), nullable=False, default="client"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    carts: Mapped[list["Cart"]] = relationship(
        back_populates="user", passive_deletes=True
    )
    invoices: Mapped[list["Invoice"]] = relationship(
        back_populates="user", passive_deletes=True
    )


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("price >= 0", name="ck_products_price_non_negative"),
        CheckConstraint("stock >= 0", name="ck_products_stock_non_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True
    )
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    stock: Mapped[int] = mapped_column(Integer, nullable=False)
    date_of_entry: Mapped[date] = mapped_column(
        Date, nullable=False, default=date.today
    )

    cart_items: Mapped[list["CartItem"]] = relationship(
        back_populates="product", passive_deletes=True
    )
    invoice_items: Mapped[list["InvoiceItem"]] = relationship(
        back_populates="product", passive_deletes=True
    )


class Cart(Base):
    __tablename__ = "carts"
    __table_args__ = (
        CheckConstraint("status IN ('open', 'completed')", name="ck_carts_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="open", index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    user: Mapped["User"] = relationship(back_populates="carts")
    items: Mapped[list["CartItem"]] = relationship(
        back_populates="cart", cascade="all, delete-orphan"
    )
    invoice: Mapped[Optional["Invoice"]] = relationship(
        back_populates="cart", uselist=False
    )


class CartItem(Base):
    __tablename__ = "cart_items"
    __table_args__ = (
        UniqueConstraint(
            "cart_id", "product_id", name="uq_cart_items_cart_product"
        ),
        CheckConstraint("quantity > 0", name="ck_cart_items_quantity_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    cart_id: Mapped[int] = mapped_column(
        ForeignKey("carts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # CASCADE aquí permite eliminar productos que nunca se vendieron limpiando carritos abiertos y los productos ya vendidos quedan protegidos por RESTRICT
    # en InvoiceItem.product_id.
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)

    cart: Mapped["Cart"] = relationship(back_populates="items")
    product: Mapped["Product"] = relationship(back_populates="cart_items")


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint(
            "status IN ('paid', 'returned')", name="ck_invoices_status"
        ),
        CheckConstraint("total >= 0", name="ck_invoices_total_non_negative"),
        CheckConstraint(
            "payment_method IN ('sinpe', 'card', 'transfer')",
            name="ck_invoices_payment_method",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_number: Mapped[str] = mapped_column(
        String(30), unique=True, nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    # unique=True impide convertir un mismo carrito en dos facturas;
    # nullable=True permite facturas administradas directamente por un admin.
    cart_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("carts.id", ondelete="SET NULL"),
        unique=True,
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="paid", index=True
    )
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    # Dirección de facturación en columnas atómicas (1FN) como registro histórico.
    billing_street: Mapped[str] = mapped_column(String(255), nullable=False)
    billing_city: Mapped[str] = mapped_column(String(100), nullable=False)
    billing_zip_code: Mapped[str] = mapped_column(String(20), nullable=False)

    # Datos de pago seguros (nunca se almacena número completo de tarjeta ni CVV).
    payment_method: Mapped[str] = mapped_column(String(20), nullable=False)
    payment_reference: Mapped[str] = mapped_column(String(100), nullable=False)
    payment_holder_name: Mapped[str] = mapped_column(
        String(100), nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    returned_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    user: Mapped["User"] = relationship(back_populates="invoices")
    cart: Mapped[Optional["Cart"]] = relationship(back_populates="invoice")
    items: Mapped[list["InvoiceItem"]] = relationship(
        back_populates="invoice", cascade="all, delete-orphan"
    )


class InvoiceItem(Base):
    __tablename__ = "invoice_items"
    __table_args__ = (
        UniqueConstraint(
            "invoice_id", "product_id", name="uq_invoice_items_invoice_product"
        ),
        CheckConstraint(
            "quantity > 0", name="ck_invoice_items_quantity_positive"
        ),
        CheckConstraint(
            "unit_price >= 0", name="ck_invoice_items_unit_price_non_negative"
        ),
        CheckConstraint(
            "subtotal >= 0", name="ck_invoice_items_subtotal_non_negative"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(
        ForeignKey("invoices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # RESTRICT impide borrar productos que ya forman parte del historial fiscal.
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    # Snapshot histórico del nombre y precio en el momento exacto de la venta.
    product_name: Mapped[str] = mapped_column(String(100), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    invoice: Mapped["Invoice"] = relationship(back_populates="items")
    product: Mapped["Product"] = relationship(back_populates="invoice_items")
