import pytest

from agent_skew.agent import parse
from agent_skew.db import Database
from agent_skew.models import FakeModel
from agent_skew.race import race
from agent_skew.report import why_broken
from agent_skew.trial import run_trial

BROKEN, KEPT = 0, 1


@pytest.fixture
def db():
    return Database("tests")


@pytest.mark.parametrize("design, left", [
    ("naive", BROKEN), ("row_version", BROKEN), ("serializable_call", BROKEN), ("check_in_tool", BROKEN),
    ("held_open", KEPT), ("checked_commit", KEPT),
])
def test_forced_timing(db, design, left):
    assert [race(design, db) for _ in range(10)] == [left] * 10


def test_careful_agents_still_hit_the_timing_bug(db):
    trial = run_trial("serializable_call", db, FakeModel(careful=True))
    assert trial["left"] == BROKEN and why_broken(trial) == "timing"


@pytest.mark.parametrize("arm", ["one_at_a_time", "held_open"])
def test_transactions_do_not_stop_a_bad_decision(db, arm):
    trial = run_trial(arm, db, FakeModel(careful=False))
    assert trial["left"] == BROKEN and why_broken(trial) == "model"


@pytest.mark.parametrize("careful", [True, False])
def test_the_fix_handles_both(db, careful):
    trial = run_trial("checked_commit", db, FakeModel(careful))
    assert trial["left"] == KEPT
    assert sorted(a["status"] for a in trial["agents"]) == ["blocked", "done"]


def test_bad_model_replies(db):
    assert parse("sorry") == parse("{bad json}") == parse("") == {}
    assert parse('Sure! {"tool": "finish"}') == {"tool": "finish"}

    class Broken:
        def ask(self, messages):
            return "hello", 1
    trial = run_trial("naive", db, Broken())
    assert trial["left"] == 2 and all(a["status"] == "gave_up" for a in trial["agents"])
