"""Transactional classification checkpoints; optional PostgreSQL via DATABASE_URL."""
import json
import os
from sqlalchemy import create_engine, MetaData, Table, Column, String, Text, select
from database import configured_url


class Store:
    def __init__(self, path):
        self.engine = create_engine(configured_url() or "sqlite:///" + str(path.resolve()), pool_pre_ping=True)
        meta = MetaData()
        self.cache = Table("medalert_classifications", meta,
                           Column("cache_key", String(64), primary_key=True),
                           Column("payload", Text, nullable=False))
        meta.create_all(self.engine)

    def get(self, key):
        with self.engine.connect() as conn:
            row = conn.execute(select(self.cache.c.payload).where(self.cache.c.cache_key == key)).first()
            return json.loads(row[0]) if row else None

    def put(self, key, value):
        from sqlalchemy.dialects.postgresql import insert as pg_insert
        from sqlalchemy.dialects.sqlite import insert as sqlite_insert
        with self.engine.begin() as conn:
            insert = pg_insert if self.engine.dialect.name == "postgresql" else sqlite_insert
            statement = insert(self.cache).values(cache_key=key, payload=json.dumps(value, ensure_ascii=False))
            conn.execute(statement.on_conflict_do_update(index_elements=["cache_key"], set_={"payload": statement.excluded.payload}))

    def close(self):
        self.engine.dispose()
