"""
Manager de usuarios (capa de negocio y persistencia vía ORM).

No importa nada de Flask: recibe datos Python limpios, gestiona sesiones y
transacciones con SQLAlchemy y lanza excepciones de dominio.
"""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from exceptions import DuplicateUsernameError, UserInUseError
from models import User


class UserManager:
    def __init__(self, session_factory):
        self.Session = session_factory

    @staticmethod
    def _to_dict(user):
        # Nunca exponemos el hash de la contraseña en las respuestas del API.
        return {
            "id": user.id,
            "username": user.username,
            "role": user.role,
            "created_at": user.created_at,
        }

    def create_user(self, username, password, role="client"):
        user = User(
            username=username,
            password=generate_password_hash(password),
            role=role,
        )
        try:
            with self.Session.begin() as session:
                session.add(user)
                # flush() ejecuta el INSERT dentro de la transacción para poblar
                # user.id y created_at antes de hacer commit al salir del bloque.
                session.flush()
            return self._to_dict(user)
        except IntegrityError as error:
            raise DuplicateUsernameError from error

    def authenticate(self, username, password):
        stmt = select(User).where(User.username == username)
        with self.Session() as session:
            user = session.scalar(stmt)
            if not user or not check_password_hash(user.password, password):
                return None
            return self._to_dict(user)

    def get_all_users(self):
        stmt = select(User).order_by(User.id)
        with self.Session() as session:
            users = session.scalars(stmt).all()
            return [self._to_dict(user) for user in users]

    def get_user_by_id(self, user_id):
        with self.Session() as session:
            user = session.get(User, user_id)
            return self._to_dict(user) if user else None

    def update_user(self, user_id, username=None, password=None, role=None):
        try:
            with self.Session.begin() as session:
                user = session.get(User, user_id)
                if not user:
                    return None

                if username is not None:
                    user.username = username
                if password is not None:
                    user.password = generate_password_hash(password)
                if role is not None:
                    user.role = role
                session.flush()
            return self._to_dict(user)
        except IntegrityError as error:
            raise DuplicateUsernameError from error

    def delete_user(self, user_id):
        try:
            with self.Session.begin() as session:
                user = session.get(User, user_id)
                if not user:
                    return None

                deleted_id = user.id
                session.delete(user)
            return deleted_id
        except IntegrityError as error:
            # ForeignKey ondelete="RESTRICT" en carts/invoices protege el historial.
            raise UserInUseError from error

    def ensure_admin(self, username, password):
        # Crear el administrador inicial si no existe
        stmt = select(User).where(User.username == username)
        with self.Session() as session:
            existing = session.scalar(stmt)
            if existing:
                return self._to_dict(existing), False

        created = self.create_user(username, password, role="admin")
        return created, True
