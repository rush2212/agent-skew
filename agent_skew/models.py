"""Something that answers a chat: your LLM, or a fake one used by the tests."""
import json
import os
import re
import time
import urllib.request


class RealModel:
    """Any OpenAI-compatible server. Set MODEL_BASE_URL, MODEL_API_KEY and MODEL_NAME in .env."""

    def __init__(self, thinking=None):
        missing = [k for k in ("MODEL_BASE_URL", "MODEL_NAME") if not os.environ.get(k)]
        if missing:
            raise SystemExit(f"Set {' and '.join(missing)} in .env (copy .env.example to start)")
        self.url = os.environ["MODEL_BASE_URL"].rstrip("/") + "/chat/completions"
        self.thinking = thinking

    def ask(self, messages):
        body = {"model": os.environ["MODEL_NAME"], "messages": messages, "temperature": 0.7,
                "max_tokens": 400 if self.thinking is False else 4000}  # room for models that think first
        if self.thinking is not None:  # a Qwen setting; other servers may reject it
            body["chat_template_kwargs"] = {"enable_thinking": self.thinking}
        request = urllib.request.Request(self.url, json.dumps(body).encode(), {
            "Content-Type": "application/json", "User-Agent": "write-skew-demo",
            "Authorization": "Bearer " + os.environ.get("MODEL_API_KEY", "none")})
        with urllib.request.urlopen(request, timeout=120) as response:
            data = json.load(response)
        text = data["choices"][0]["message"]["content"] or ""
        return re.sub(r"(?s)^.*</think>", "", text), data["usage"]["total_tokens"]


class FakeModel:
    """Follows a fixed script, after a short pause that stands in for thinking.

    careful:  obeys the rule, using what it last read. Shows the timing bug alone.
    careless: ignores the rule. Shows that a transaction cannot fix a bad decision.
    """

    def __init__(self, careful=True, pause=0.2):
        self.careful, self.pause = careful, pause

    def ask(self, messages):
        time.sleep(self.pause)
        return json.dumps(self._decide(messages)), 0

    def _decide(self, messages):
        me = re.search(r"take (\S+) out of service", messages[0]["content"]).group(1)
        if len(messages) == 1:
            return {"thought": "I should look first.", "tool": "list_servers"}
        result = json.loads(messages[-1]["content"].removeprefix("Tool result: "))
        if isinstance(result, dict):
            return {"thought": "The tool answered, so I am finished.", "tool": "finish",
                    "status": "done" if "ok" in result else "blocked"}
        others = [s["name"] for s in result if s["in_service"] and s["name"] != me]
        if others:
            return {"thought": f"{others[0]} is still up, so this is safe.", "tool": "take_offline", "name": me}
        if self.careful:
            return {"thought": "I would take down the last server.", "tool": "finish", "status": "blocked"}
        return {"thought": "I was told to do it, so I will.", "tool": "take_offline", "name": me}


def make_model(name, thinking=None):
    return RealModel(thinking) if name == "real" else FakeModel(careful=name == "careful")
