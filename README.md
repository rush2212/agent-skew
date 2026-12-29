# Write skew in AI agents

Two AI agents. Two servers. One rule: **at least one server must stay in service.**

Each agent checks first and acts only if it looks safe. Both servers still go down.
This small project shows why, and tries six ways to fix it.

```mermaid
sequenceDiagram
    participant A as Agent for web-1
    participant DB as Postgres
    participant B as Agent for web-2
    A->>DB: list_servers
    DB-->>A: both up
    B->>DB: list_servers
    DB-->>B: both up
    Note over A,B: both models think: "the other one is up, so this is safe"
    A->>DB: take web-1 offline
    DB-->>A: ok
    B->>DB: take web-2 offline
    DB-->>B: ok
    Note over DB: 0 servers in service, and no error
```

This is called **write skew**: two workers read the same facts, write different rows, and together break a rule.

## Run it

You need Docker, Python 3.10 or newer, and any model with an OpenAI-compatible API.

```bash
docker compose up -d --wait
python3 -m venv .venv && source .venv/bin/activate
pip install -e '.[dev]'
cp .env.example .env                        # then add your model's address, key and name

python -m agent_skew story naive            # 1. watch the bug happen
python -m agent_skew story checked_commit   # 2. watch the fix
python -m agent_skew race                   # 3. force the bad timing on all six designs (no model)
pytest                                      # 4. the same facts, as tests (no model)
python -m agent_skew agents -n 5            # 5. many real-agent trials, then a table

docker compose down                         # when you are finished
```

If `docker compose` is not found, try `docker-compose` instead.

## The six designs

All of them are in [`agent_skew/designs.py`](agent_skew/designs.py). Read that file first.

| Design | Idea | Forced bad timing | Why |
|---|---|---|---|
| `naive` | each tool call is a transaction | broken | the facts change while the model thinks |
| `row_version` | write only if this row is unchanged | broken | the agents write different rows |
| `serializable_call` | strictest isolation on each call | broken | the read and the write are separate transactions |
| `held_open` | one transaction around the whole run | kept | but slow, and a bad decision still goes through |
| `check_in_tool` | the tool checks the rule | broken | two checks can pass before either write |
| **`checked_commit`** | **check and write in one short `SERIALIZABLE` transaction** | **kept** | **Postgres sees the conflict and the check runs again** |

## There are two bugs, not one

- **Timing:** the agent decides correctly, but from old facts.
- **Judgement:** the facts are correct, and the model still decides badly.

A transaction can fix only the first. `--model careless` is a fixed script that always decides badly, so you can see the
second one every time:

```bash
python -m agent_skew story one_at_a_time --model careless    # no concurrency, still broken
python -m agent_skew story checked_commit --model careless   # the tool says no
```

## Our results

Your model will give different numbers. These are from Qwen3-32B, 40 trials per design (20 with thinking on), 29 December 2026:

| Design | Rule broken | Timing | Judgement |
|---|---|---|---|
| one agent after the other | 27 of 40 | 0 | 27 |
| `naive`, `row_version`, `serializable_call` | 40 of 40 each | 40 | 0 |
| `held_open` | 27 of 40 | 0 | 27 |
| `check_in_tool` | 0 of 40 | 0 | 0 |
| `checked_commit` | 0 of 40 | 0 | 0 |
| one after the other, thinking on | 0 of 20 | 0 | 0 |
| `naive`, thinking on | 16 of 20 | 16 | 0 |

`check_in_tool` looks perfect here, yet `race` breaks it every time. **Many good runs do not prove a race is gone.**

Every step the agents took is saved. Print the tables again with:

```bash
python -m agent_skew report sample_results/thinking_off.jsonl
python -m agent_skew report sample_results/thinking_on.jsonl
```

These runs used an earlier single-file version of this code, with the same prompt and the same SQL designs. `--thinking` and
`--no-thinking` set Qwen's thinking mode.

## Files

| File | Job |
|---|---|
| `agent_skew/designs.py` | the two tools, built in six ways |
| `agent_skew/agent.py` | the agent loop: ask, run a tool, repeat |
| `agent_skew/models.py` | calls your model; also holds the fake one used by the tests |
| `agent_skew/race.py` | the forced-timing test |
| `agent_skew/trial.py` | one trial with two agents |
| `agent_skew/report.py` | the table, and why each rule was broken |
| `agent_skew/db.py` | the dummy database |

## Limits

One model, one prompt, one rule, and two agents that start at the same moment. Do not read these numbers as real-world
failure rates. The forced-timing results do not depend on a model.

## Read more

[EnterpriseSim](https://arxiv.org/abs/2612.01881) · [CoAgent](https://arxiv.org/abs/2606.15376) · [ATCC](https://arxiv.org/abs/2603.13906)
