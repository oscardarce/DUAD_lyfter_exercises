"""
Administración de la conexión ORM con SQLAlchemy.

Encapsula la creación del engine, la fábrica de sesiones y la inicialización
de tablas vía ORM (sin scripts SQL manuales ni cambios directos en pgAdmin).
"""

from sqlalchemy import URL, create_engine, event, inspect
from sqlalchemy.orm import sessionmaker

from config import DB_HOST, DB_NAME, DB_PASSWORD, DB_PORT, DB_USER
from models import Base


class DbConnection:
    def __init__(
        self,
        db_name=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
        host=DB_HOST,
        port=DB_PORT,
        database_url=None,
    ):
        self.db_name = db_name
        self.user = user
        self.password = password
        self.host = host
        self.port = port

        # create_engine lazy: configura el pool de conexiones, pero no abre una conexión hasta ejecutar la primera operación.
        self.engine = create_engine(database_url or self.build_uri())

        # En pruebas con SQLite en memoria, las Foreign Keys vienen apagadas por
        # defecto; activar PRAGMA foreign_keys=ON replica RESTRICT/CASCADE igual
        # que en PostgreSQL.
        if self.engine.dialect.name == "sqlite":
            @event.listens_for(self.engine, "connect")
            def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record):
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()

        # expire_on_commit=False permite seguir leyendo los atributos ya cargado de un objeto  después de cerrar el commit.
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)

    def build_uri(self):
        # URL.create escapa automáticamente caracteres especiales en credenciales.
        return URL.create(
            drivername="postgresql+psycopg2",
            username=self.user,
            password=self.password,
            host=self.host,
            port=self.port,
            database=self.db_name,
        )

    def setup_database(self):
        #Crear únicamente las tablas faltantes registradas en Base.metadata."""
        existing_tables = set(inspect(self.engine).get_table_names())
        Base.metadata.create_all(self.engine)

        table_states = {}
        for table in Base.metadata.sorted_tables:
            state = "ya existía" if table.name in existing_tables else "creada"
            table_states[table.name] = state
            print(f"'{table.name}': {state}")
        return table_states
