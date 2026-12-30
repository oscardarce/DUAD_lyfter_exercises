"""
Manager de productos (capa de negocio y persistencia vía ORM).

Encapsula todas las operaciones CRUD de productos sin depender de Flask.
"""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from exceptions import ProductInUseError
from models import Product


ALLOWED_UPDATE_FIELDS = {"name", "description", "price", "stock", "date_of_entry"}


class ProductManager:
    def __init__(self, session_factory):
        self.Session = session_factory

    @staticmethod
    def _to_dict(product):
        return {
            "id": product.id,
            "name": product.name,
            "description": product.description,
            "price": product.price,
            "stock": product.stock,
            "date_of_entry": product.date_of_entry,
        }

    def create_product(
        self, name, price, stock, description=None, date_of_entry=None
    ):
        product_data = {
            "name": name,
            "description": description,
            "price": price,
            "stock": stock,
        }
        if date_of_entry is not None:
            product_data["date_of_entry"] = date_of_entry

        product = Product(**product_data)
        with self.Session.begin() as session:
            session.add(product)
            session.flush()
        return self._to_dict(product)

    def get_all_products(self):
        stmt = select(Product).order_by(Product.id)
        with self.Session() as session:
            products = session.scalars(stmt).all()
            return [self._to_dict(product) for product in products]

    def get_product_by_id(self, product_id):
        with self.Session() as session:
            product = session.get(Product, product_id)
            return self._to_dict(product) if product else None

    def update_product(self, product_id, **updates):
        with self.Session.begin() as session:
            product = session.get(Product, product_id)
            if not product:
                return None

            for field, value in updates.items():
                if field in ALLOWED_UPDATE_FIELDS:
                    setattr(product, field, value)
            session.flush()
        return self._to_dict(product)

    def delete_product(self, product_id):
        try:
            with self.Session.begin() as session:
                product = session.get(Product, product_id)
                if not product:
                    return None

                deleted_id = product.id
                session.delete(product)
            return deleted_id
        except IntegrityError as error:
            # ForeignKey ondelete="RESTRICT" en InvoiceItem.product_id impide
            # borrar un producto que ya forma parte de una factura histórica.
            raise ProductInUseError from error
