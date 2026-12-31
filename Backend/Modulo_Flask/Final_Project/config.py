import os
from pathlib import Path


# Se calcula de forma relativa funciona en cualquier máquina y sistema operativo.
BASE_DIRECTORY = Path(__file__).resolve().parent
KEYS_DIRECTORY = BASE_DIRECTORY / "keys"

# --- JWT (RS256) ---
PRIVATE_KEY_PATH = Path(
    os.getenv("JWT_PRIVATE_KEY_PATH") or str(KEYS_DIRECTORY / "private_key.pem")
)
PUBLIC_KEY_PATH = Path(
    os.getenv("JWT_PUBLIC_KEY_PATH") or str(KEYS_DIRECTORY / "public_key.pem")
)
JWT_TOKEN_DURATION_MINUTES = int(os.getenv("JWT_TOKEN_DURATION_MINUTES") or "60")

# --- Conexión a la base de datos de PostgreSQL ---

DB_NAME = os.getenv("DB_NAME") or "final_project"
DB_USER = os.getenv("DB_USER") or "postgres"
DB_PASSWORD = os.getenv("DB_PASSWORD") or "1234"
DB_HOST = os.getenv("DB_HOST") or "localhost"
DB_PORT = int(os.getenv("DB_PORT") or "5432")

# --- Redis ---

REDIS_HOST = os.getenv("REDIS_HOST") or "localhost"
REDIS_PORT = int(os.getenv("REDIS_PORT") or "6379")
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD") or None # `or None` evita enviar una contraseña vacía ("") cuando Redis local no usa AUTH.
REDIS_DB = int(os.getenv("REDIS_DB") or "0")

# --- TTL de caché (en segundos) ---
PRODUCT_CACHE_TTL = int(os.getenv("PRODUCT_CACHE_TTL") or "300")
INVOICE_CACHE_TTL = int(os.getenv("INVOICE_CACHE_TTL") or "600")
