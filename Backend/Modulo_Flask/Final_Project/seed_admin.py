# Uso:
#    python seed_admin.py

import os

from db_connection import DbConnection
from managers import UserManager


def seed_admin(username=None, password=None, db_connection=None):
    admin_username = username or os.getenv("ADMIN_USERNAME", "admin")
    admin_password = password or os.getenv("ADMIN_PASSWORD", "1234")

    connection = db_connection or DbConnection()
    connection.setup_database()

    user_manager = UserManager(connection.Session)
    admin_user, created = user_manager.ensure_admin(
        admin_username, admin_password
    )
    return admin_user, created


if __name__ == "__main__":
    user, created = seed_admin()
    if created:
        print(
            f"Administrador inicial creado: id={user['id']}, "
            f"username='{user['username']}', role='{user['role']}'"
        )
    else:
        print(
            f"El administrador '{user['username']}' ya existe "
            f"(id={user['id']}, role='{user['role']}')."
        )
