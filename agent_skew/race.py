"""The forced-timing test: make the worst moment happen every time, with no model at all.

Running agents again and again finds a race only if you are lucky. A barrier makes both sides wait for
each other, so both have read before either one writes.
"""
import threading

from psycopg.errors import SerializationFailure

from .designs import DESIGNS
from .trial import run_both


def race(design_name, db):
    """Returns how many servers are left in service. 0 means the rule was broken."""
    db.reset()
    design = DESIGNS[design_name]
    both_have_read = threading.Barrier(2, timeout=10)
    both_have_checked = threading.Barrier(2, timeout=10)

    def agent(name):
        checked_before = False

        def pause_between_check_and_write():
            nonlocal checked_before
            if not checked_before:  # a retry must not wait: the other side has moved on
                checked_before = True
                both_have_checked.wait()

        for attempt in range(5):
            tools = design(db, pause_between_check_and_write)
            try:
                servers = tools.list_servers()
                if attempt == 0:
                    both_have_read.wait()
                if any(s["in_service"] for s in servers if s["name"] != name):  # a perfectly careful agent
                    tools.take_offline(name)
                tools.finish()
                return
            except SerializationFailure:
                pass  # HeldOpen: start again
            finally:
                tools.close()

    run_both(agent)
    return db.servers_left()
