"""The dummy world: two servers in one Postgres table."""
import os

import psycopg
from psycopg import sql

DSN = os.environ.get("DEMO_DSN", "postgresql://postgres:demo@127.0.0.1:55439/postgres")


class Database:
    """One private copy of the world. Each copy is a Postgres schema, so many trials can run at once."""

    def __init__(self, schema="demo"):
        self.schema = schema
        with psycopg.connect(DSN) as conn:
            # The lock stops two processes from creating the same schema at the same moment.
            conn.execute("SELECT pg_advisory_xact_lock(1)")
            conn.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(schema)))

    def connect(self):
        return psycopg.connect(DSN, options=f"-c search_path={self.schema}")

    def reset(self):
        """Both servers are in service again."""
        with self.connect() as conn:
            conn.execute("DROP TABLE IF EXISTS servers")
            conn.execute("""CREATE TABLE servers (
                name       text PRIMARY KEY,
                in_service boolean NOT NULL,
                version    integer NOT NULL
            )""")
            conn.execute("INSERT INTO servers VALUES ('web-1', true, 1), ('web-2', true, 1)")

    def servers_left(self):
        """The rule: this must never be 0."""
        with self.connect() as conn:
            return conn.execute("SELECT count(*) FROM servers WHERE in_service").fetchone()[0]
