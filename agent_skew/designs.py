"""The heart of the project: the same two tools, built in six ways.

Read from top to bottom. Each class changes one thing about the class it extends.
"""
from psycopg import IsolationLevel
from psycopg.errors import SerializationFailure

OFFLINE = "UPDATE servers SET in_service = false, version = version + 1 WHERE name = %s"


class Naive:
    """1. Each tool call is its own transaction, with Postgres's default isolation."""

    isolation = IsolationLevel.READ_COMMITTED

    def __init__(self, db, before_write=lambda: None):
        self.conn = db.connect()
        self.conn.isolation_level = self.isolation
        self.before_write = before_write  # the forced-timing test pauses here
        self.db_retries = 0

    def list_servers(self):
        rows = self.conn.execute("SELECT name, in_service FROM servers ORDER BY name").fetchall()
        self.conn.commit()
        return [{"name": name, "in_service": up} for name, up in rows]

    def take_offline(self, name):
        changed = self.conn.execute(OFFLINE, (name,)).rowcount
        self.conn.commit()
        return {"ok": f"{name} is offline"} if changed else {"error": "unknown server"}

    def finish(self):
        """Called once, when the agent says it is finished."""

    def close(self):
        self.conn.close()


class RowVersion(Naive):
    """2. Optimistic locking: write only if this row has not changed since we read it.

    Fails because the two agents write DIFFERENT rows. Neither row's version changed.
    """

    def __init__(self, *args):
        super().__init__(*args)
        self.seen = {}

    def list_servers(self):
        rows = self.conn.execute("SELECT name, in_service, version FROM servers ORDER BY name").fetchall()
        self.conn.commit()
        self.seen = {name: version for name, _, version in rows}
        return [{"name": name, "in_service": up} for name, up, _ in rows]

    def take_offline(self, name):
        changed = self.conn.execute(OFFLINE + " AND version = %s", (name, self.seen.get(name))).rowcount
        self.conn.commit()
        return {"ok": f"{name} is offline"} if changed else {"error": "unknown server, or changed since you listed it"}


class SerializableCall(Naive):
    """3. The strictest isolation level, on every tool call.

    Fails because the read committed before the write began. Postgres sees two unrelated transactions.
    """

    isolation = IsolationLevel.SERIALIZABLE


class HeldOpen(Naive):
    """4. One SERIALIZABLE transaction around the whole agent run, including the model's thinking.

    Stops the timing bug. But a conflict throws away the whole run, and a bad decision still goes through.
    """

    isolation = IsolationLevel.SERIALIZABLE

    def list_servers(self):
        rows = self.conn.execute("SELECT name, in_service FROM servers ORDER BY name").fetchall()
        return [{"name": name, "in_service": up} for name, up in rows]  # no commit

    def take_offline(self, name):
        changed = self.conn.execute(OFFLINE, (name,)).rowcount
        return {"ok": f"{name} is offline"} if changed else {"error": "unknown server"}  # no commit

    def finish(self):
        self.conn.commit()  # a conflict raises SerializationFailure, here or in the calls above


class CheckInTool(Naive):
    """5. The tool checks the rule itself, with default isolation.

    Looks fixed, but two checks can still both pass before either write. The gap is only smaller.
    """

    def take_offline(self, name):
        result = self._check_and_write(name)
        self.conn.commit()
        return result

    def _check_and_write(self, name):
        others = self.conn.execute(
            "SELECT count(*) FROM servers WHERE in_service AND name <> %s", (name,)).fetchone()[0]
        if others == 0:
            return {"error": f"refused: {name} is the last server in service"}
        self.before_write()
        changed = self.conn.execute(OFFLINE, (name,)).rowcount
        return {"ok": f"{name} is offline"} if changed else {"error": "unknown server"}


class CheckedCommit(CheckInTool):
    """6. THE FIX: check and write in one short SERIALIZABLE transaction.

    On a conflict we retry two SQL statements, not a conversation. The check runs again with fresh data.
    """

    isolation = IsolationLevel.SERIALIZABLE

    def take_offline(self, name):
        for _ in range(5):
            try:
                return super().take_offline(name)
            except SerializationFailure:
                self.conn.rollback()
                self.db_retries += 1
        return {"error": "conflict, try again"}


DESIGNS = {
    "naive": Naive,
    "row_version": RowVersion,
    "serializable_call": SerializableCall,
    "held_open": HeldOpen,
    "check_in_tool": CheckInTool,
    "checked_commit": CheckedCommit,
}
