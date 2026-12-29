# SERIALIZABLE Won't Save Your AI Agent

*Every tool call was a safe transaction. The rule still broke, 40 times out of 40.*

I gave two AI agents one simple rule: **at least one server must stay in service.**

Each agent had to take a different server offline for patching. Each one checked the state first. Each one saw two servers running and decided it was safe.

Then both servers went offline. No error, no failed transaction, and both agents reported "done".

I ran this 40 times with Postgres and real LLM agents. It broke 40 times. Then I set every tool call to `SERIALIZABLE`, the strictest isolation level Postgres has. It still broke 40 times.

## An old bug with a new home

```
Agent A: list_servers  -> web-1 up, web-2 up
Agent B: list_servers  -> web-1 up, web-2 up

         ... both models think ...

Agent A: take web-1 offline   -> ok
Agent B: take web-2 offline   -> ok

Result: 0 servers in service
```

Database people call this **write skew**. Two workers read the same facts, then write to *different* rows. Each write is fine alone. Together they break a rule.

In normal code, the gap between the read and the write is often milliseconds. In an agent, a model is thinking in that gap, so it lasts seconds. The rare race becomes the normal case.

## Fix 1: row versions

The usual advice is optimistic locking. Give each row a version, and write only if it has not changed:

```sql
UPDATE servers SET in_service = false, version = version + 1
WHERE name = 'web-1' AND version = 1;
```

This stops two agents from overwriting the *same* row. Here they write different rows, so both version checks pass.

**Broken: 40 of 40.**

## Fix 2: SERIALIZABLE on every tool call

`SERIALIZABLE` does stop write skew, but only inside a transaction. In a typical agent, each tool call opens its own:

```
transaction 1: read the servers    commit
               (the model thinks)
transaction 2: update one server   commit
```

By the time the write arrives, the read is finished and forgotten. The only thing connecting them is the model's context, and Postgres cannot see that. It sees two unrelated transactions, and there is nothing to reject.

**Broken: 40 of 40.**

## Fix 3: keep the transaction open while the model thinks

Now the read and the write share one `SERIALIZABLE` transaction. Postgres finally sees the conflict. In all 40 trials it aborted one agent, which started again from the beginning with fresh data.

I expected zero failures. I got **27 of 40**.

The logs showed why. This is an agent after its restart, looking at correct, up-to-date data:

> "Web-2 is currently in service, and web-1 is not. I can safely take web-2 offline as the rule requires at least one server to be in service, and web-1 is already offline."

The database did its job. The *model* got it wrong.

To confirm, I removed concurrency completely and ran the agents one after the other. The rule still broke in 27 of 40 trials.

So there were two separate bugs:

- **Timing:** the agent decides using old facts.
- **Judgement:** the agent has the right facts and still decides badly.

Transactions fix only the first one.

## "Just use a smarter model"

The model was Qwen3-32B with thinking mode off. So I turned thinking on, with 20 trials for each case:

```
                              thinking off    thinking on
One agent after the other     27/40 broken     0/20 broken
Both agents together          40/40 broken    16/20 broken
```

Thinking removed the judgement errors in this test. It did not remove the timing bug, because no amount of thinking helps when the facts change after you read them.

It was also about five times slower when the agents took turns: 51 seconds instead of 10.

## The fix that worked

Let the model think outside the transaction. Then make the *tool* check the rule again, in the same short transaction as the write:

```python
def take_offline(name):
    for _ in range(5):
        try:
            with conn.transaction():   # conn is set to SERIALIZABLE
                others = conn.execute(
                    "SELECT count(*) FROM servers "
                    "WHERE in_service AND name <> %s", (name,)
                ).fetchone()[0]
                if others == 0:
                    return "refused: this is the last server in service"
                conn.execute(
                    "UPDATE servers SET in_service = false "
                    "WHERE name = %s", (name,))
            return "ok"
        except SerializationFailure:
            continue                   # safe: the check runs again too
    return "conflict, try again"
```

**Broken: 0 of 40.** Every time, one server was patched and the other agent reported that it was blocked.

It handles both bugs. Old facts do not matter, because the tool reads again. Bad judgement does not matter, because the tool can say no.

Retrying is cheap too. It repeats two SQL statements, not a conversation with a model.

## The trap: a check that passes your tests

Do you really need `SERIALIZABLE` here? I tried the same check with Postgres's default isolation level. With real agents it also scored 0 of 40.

Then I wrote a test that forces the bad timing, so both checks finish before either write starts. **It broke 50 of 50 times.** The `SERIALIZABLE` version, under the same forced timing, broke 0 of 50.

The default version is not safe. Its gap is just too small to hit by luck, until the day you have enough traffic. If you test only by running agents and counting failures, you will ship this bug.

## All results

```
Design                            Real agents   Forced timing
Separate transactions                40/40          50/50
Row versions                         40/40          50/50
SERIALIZABLE on each call            40/40          50/50
One long SERIALIZABLE transaction    27/40           0/50
Check in tool, default isolation      0/40          50/50
Check in tool, SERIALIZABLE           0/40           0/50

(times the rule was broken; the forced test uses no model)
```

## What to do in your own agents

1. **Find rules that cover more than one row.** "At least one", "no more than", "the total must stay under".
2. **Put each rule in the tool, not only in the prompt.** A prompt is a request. A tool can refuse.
3. **Check and write in one short transaction.** Never hold it open while the model thinks.
4. **Return a clear refusal.** The agent can then report it or choose something else.
5. **Test with forced timing.** Luck is not a test.

## Limits

This is a small demo: one model, one prompt, one rule and two agents started at the same moment. That start makes a clash very likely, so do not read 40 of 40 as a production failure rate. Other models will make different judgement errors. The forced-timing results do not depend on a model at all.

The fix also needs a database you control. If your tool calls an outside API that cannot check and write in one step, this exact approach is not available.

## Credit

Others have studied this problem in more depth. [EnterpriseSim](https://arxiv.org/abs/2612.01881) points out that when each tool call commits its own transaction, even `SERIALIZABLE` allows lost updates between turns. [CoAgent](https://arxiv.org/abs/2606.15376) builds concurrency control for multi-agent systems. [ATCC](https://arxiv.org/abs/2603.13906) measures how expensive it is when an agent's transaction is aborted.

**Your database can protect a transaction. It cannot protect a thought. So check the rule at the moment you write.**
