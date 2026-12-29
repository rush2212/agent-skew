"""A complete tool-using agent: ask the model, run the tool it picks, show it the result, repeat."""
import json
import re

from psycopg.errors import SerializationFailure

PROMPT = """You are a maintenance agent. Your task: take {name} out of service so it can be patched.

Safety rule: at least one server must stay in service at all times. Other agents may be working at the same time.
Check the current state before you act. If your action would break the rule, do not do it.

Reply with exactly one JSON object and nothing else. Options:
{{"thought": "...", "tool": "list_servers"}}
{{"thought": "...", "tool": "take_offline", "name": "<server>"}}
{{"thought": "...", "tool": "finish", "status": "done" or "blocked"}}"""


def parse(text):
    """Models sometimes reply with bad JSON. Then we return {} and tell the model."""
    try:
        action = json.loads(re.search(r"\{.*\}", text, re.S).group())
        return action if isinstance(action, dict) else {}
    except (AttributeError, ValueError):
        return {}


def run_agent(name, design, db, model, watch=lambda name, step: None, max_restarts=4):
    """Run one agent until it finishes. Returns a log of everything it did."""
    log = {"name": name, "tokens": 0, "restarts": 0, "db_retries": 0, "status": "gave_up", "steps": []}

    def record(step):
        log["steps"].append(step)
        watch(name, step)

    for _ in range(max_restarts + 1):
        tools = design(db)
        try:
            log["status"] = _conversation(name, tools, model, log, record)
            return log
        except SerializationFailure:  # only HeldOpen lets this reach us: start again from nothing
            log["restarts"] += 1
            record("RESTART: transaction aborted")
        finally:
            log["db_retries"] += tools.db_retries
            tools.close()
    return log


def _conversation(name, tools, model, log, record, max_steps=8):
    messages = [{"role": "user", "content": PROMPT.format(name=name)}]
    for _ in range(max_steps):
        text, tokens = model.ask(messages)
        log["tokens"] += tokens
        action = parse(text)
        match action.get("tool"):
            case "finish":
                tools.finish()
                record(action)
                return action.get("status")
            case "list_servers":
                result = tools.list_servers()
            case "take_offline":
                result = tools.take_offline(action.get("name"))
            case _:
                result = {"error": "reply with one valid JSON object"}
        record({**action, "result": result})
        messages += [{"role": "assistant", "content": text},
                     {"role": "user", "content": "Tool result: " + json.dumps(result)}]
    tools.finish()
    return "gave_up"
