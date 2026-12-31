"""
Capa de caché con Redis (CacheManager, EntityCache e InvoiceCache).

- Si Redis no está disponible o falla temporalmente, las operaciones devuelven
  None/False en silencio para que el API siga funcionando contra PostgreSQL.
- Todas las keys se construyen de forma determinística (sin usar KEYS *).
"""

import json

import redis

from config import (
    INVOICE_CACHE_TTL,
    PRODUCT_CACHE_TTL,
    REDIS_DB,
    REDIS_HOST,
    REDIS_PASSWORD,
    REDIS_PORT,
)
from models import VALID_INVOICE_STATUSES


class CacheManager:
    def __init__(
        self,
        host=REDIS_HOST,
        port=REDIS_PORT,
        password=REDIS_PASSWORD,
        db=REDIS_DB,
        client=None,
    ):
        self.redis_client = client or redis.Redis(
            host=host,
            port=port,
            password=password,
            db=db,
            socket_connect_timeout=1,
            socket_timeout=1,
        )

    def store_data(self, key, value, time_to_live=None):
        try:
            if time_to_live is None:
                self.redis_client.set(key, value)
            else:
                self.redis_client.setex(key, time_to_live, value)
            return True
        except redis.RedisError:
            return False

    def get_data(self, key):
        try:
            output = self.redis_client.get(key)
            if output is None:
                return None
            return output.decode("utf-8") if isinstance(output, bytes) else output
        except redis.RedisError:
            return None

    def store_json(self, key, data, time_to_live=None):
        return self.store_data(key, json.dumps(data), time_to_live)

    def get_json(self, key):
        raw = self.get_data(key)
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return None

    def delete_data(self, *keys):
        if not keys:
            return 0
        try:
            return self.redis_client.delete(*keys)
        except redis.RedisError:
            return 0


class EntityCache:
    """Cachea listas y detalles JSON de una entidad bajo un prefijo común."""

    def __init__(self, cache_manager, prefix, default_ttl=PRODUCT_CACHE_TTL):
        self.cache = cache_manager
        self.prefix = prefix
        self.default_ttl = default_ttl

    def list_key(self):
        return f"{self.prefix}:list"

    def detail_key(self, entity_id):
        return f"{self.prefix}:{entity_id}"

    def get_list(self):
        return self.cache.get_json(self.list_key())

    def store_list(self, data, ttl=None):
        effective_ttl = self.default_ttl if ttl is None else ttl
        return self.cache.store_json(self.list_key(), data, effective_ttl)

    def get_detail(self, entity_id):
        return self.cache.get_json(self.detail_key(entity_id))

    def store_detail(self, entity_id, data, ttl=None):
        effective_ttl = self.default_ttl if ttl is None else ttl
        return self.cache.store_json(
            self.detail_key(entity_id), data, effective_ttl
        )

    def invalidate_list(self):
        self.cache.delete_data(self.list_key())

    def invalidate_many(self, entity_ids):
        keys = [self.detail_key(entity_id) for entity_id in set(entity_ids)]
        keys.append(self.list_key())
        self.cache.delete_data(*keys)

    def invalidate(self, entity_id):
        self.invalidate_many([entity_id])


class InvoiceCache:
    """
    Cachea facturas por número y listados segmentados por usuario/estado.

    Segmentar por user_id evita mezclar facturas entre clientes distintos, y
    conocer los estados posibles ('paid', 'returned') permite invalidar de
    forma exacta sin recorrer todas las keys de Redis.
    """

    def __init__(self, cache_manager, default_ttl=INVOICE_CACHE_TTL):
        self.cache = cache_manager
        self.default_ttl = default_ttl

    @staticmethod
    def detail_key(invoice_number):
        return f"invoices:detail:{invoice_number}"

    @staticmethod
    def list_key(user_id=None, status=None):
        scope = f"user:{user_id}" if user_id is not None else "all"
        suffix = f":status:{status}" if status is not None else ""
        return f"invoices:list:{scope}{suffix}"

    def get_detail(self, invoice_number):
        return self.cache.get_json(self.detail_key(invoice_number))

    def store_detail(self, invoice_number, data, ttl=None):
        effective_ttl = self.default_ttl if ttl is None else ttl
        return self.cache.store_json(
            self.detail_key(invoice_number), data, effective_ttl
        )

    def get_list(self, user_id=None, status=None):
        return self.cache.get_json(self.list_key(user_id, status))

    def store_list(self, data, user_id=None, status=None, ttl=None):
        effective_ttl = self.default_ttl if ttl is None else ttl
        return self.cache.store_json(
            self.list_key(user_id, status), data, effective_ttl
        )

    def invalidate_for_user(self, user_id, invoice_number=None):
        keys = [self.list_key(None, None), self.list_key(user_id, None)]
        for status in VALID_INVOICE_STATUSES:
            keys.append(self.list_key(None, status))
            keys.append(self.list_key(user_id, status))
        if invoice_number is not None:
            keys.append(self.detail_key(invoice_number))
        self.cache.delete_data(*keys)
