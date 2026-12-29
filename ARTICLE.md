# The Database Was Correct. The AI Agent Still Broke the Rule

*A practical demonstration of why transaction safety does not automatically extend across an AI agent's entire decision process.*

[Source code](https://github.com/rush2212/agent-skew)

Two AI agents were managing two web servers. Their only rule was simple: **at least one server must remain in service.**

Every database operation was transactional. The rule still failed 40 out of 40 times.

Each agent had to take a different server offline for patching. Each one checked the state first. Each one saw two servers running and decided it was safe.

Then both servers went offline. No error, no failed transaction, and both agents reported "done".

I ran this 40 times with PostgreSQL and real LLM agents. It broke 40 times. Then I set every tool call to `SERIALIZABLE`, PostgreSQL's strongest standard transaction isolation level. It still broke 40 times.

The problem was not that PostgreSQL had made a bad decision. The problem was that the database could only protect each transaction. It could not protect the gap between the agent's read and write while the model was thinking.

## The setup

The experiment has two agents, two tools, and one PostgreSQL database:

```
Agent A ─┐
         ├──> tool call ───> PostgreSQL
Agent B ─┘
```

The agents can list servers and take a server offline. The invariant is that at least one server must always remain in service.

![Two agents create a write-skew race](https://raw.githubusercontent.com/rush2212/agent-skew/master/assets/write-skew-race.png)

*Figure 1: Each agent makes a locally safe decision, but the combined result breaks the rule.*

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

## Fix 2: `SERIALIZABLE` on every tool call

`SERIALIZABLE` does stop write skew, but only inside a transaction. In a typical agent, each tool call opens its own:

```
transaction 1: read the servers    commit
               (the model thinks)
transaction 2: update one server   commit
```

![The model thinks between independent transactions](https://raw.githubusercontent.com/rush2212/agent-skew/master/assets/transaction-boundary.png)

*Figure 2: `SERIALIZABLE` cannot protect a read that was committed before the model made its decision.*

The key distinction is between the context remembered by the agent and the context protected by the database:

![Tool context versus database transaction context](https://raw.githubusercontent.com/rush2212/agent-skew/master/assets/tool-context-vs-db-context.png)

*Figure 3: The agent context spans multiple tool calls, while each database transaction ends at `COMMIT`.*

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

The model may decide what it wants to do, but the tool must make the final safety decision.

![The safe check-and-write pattern](https://raw.githubusercontent.com/rush2212/agent-skew/master/assets/safe-check-and-write.png)

*Figure 4: The tool rechecks the invariant immediately before writing.*

Retrying is cheap too. It repeats two SQL statements, not a conversation with a model.

## What this looks like in production

The demo has two agents and two rows. A production system may have millions of users and thousands of concurrent commands. The principle stays the same, but the invariant needs an explicit owner.

![Production system design](https://raw.githubusercontent.com/rush2212/agent-skew/master/assets/production-system-design.png)

*Figure 5: Scale everything around the invariant. Keep the final check and write on one authoritative path.*

For a more detailed view of the components and data flow:

![Detailed production architecture for invariant-safe agents](https://raw.githubusercontent.com/rush2212/agent-skew/master/assets/production-system-design-detailed.png)

*Figure 6: The slow LLM path is separated from the fast command path. Only the invariant command service can mutate protected state.*

The request lifecycle is equally important:

![Production request lifecycle](https://raw.githubusercontent.com/rush2212/agent-skew/master/assets/production-request-lifecycle.png)

*Figure 7: Duplicate requests return their saved result; serialization conflicts retry with backoff.*

The database model should make the invariant visible rather than hiding it in an expensive query:

![Database schema for an invariant-safe command](https://raw.githubusercontent.com/rush2212/agent-skew/master/assets/database-invariant-schema.png)

*Figure 8: The pool aggregate row is locked while the server, idempotency record, and outbox event are updated.*

A practical production design looks like this:

1. **Keep the model outside the transaction.** The agent can reason, call read-only APIs, and take as long as it needs.
2. **Send mutations to a stateless command service.** This service authenticates the request, applies rate limits, and owns the business rule.
3. **Partition the invariant.** Instead of one global lock for every customer, define the smallest scope that must remain consistent: a tenant, server pool, account, or reservation group.
4. **Store one aggregate row per scope.** Lock that row or update it atomically. This serializes only commands that can actually conflict.
5. **Write the state and the idempotency record together.** A retry with the same request ID returns the original result instead of performing the action twice.
6. **Publish side effects through an outbox.** Notifications, analytics, and cache invalidation happen after the state change without weakening the invariant.
7. **Use replicas and caches for display, never for the final safety check.** The authoritative primary database must make that decision.

For example, instead of counting every server on every request, keep an invariant row for each server pool:

```sql
BEGIN;

-- Lock one aggregate row for this pool, not the whole database.
SELECT in_service_count FROM server_pools
WHERE id = $1 FOR UPDATE;

-- In application code: if in_service_count <= 1, ROLLBACK and refuse.
-- Otherwise update the selected server in the same transaction.
UPDATE servers
SET in_service = false
WHERE pool_id = $1 AND name = $2 AND in_service = true;

-- Run this only when the server update changed one row.
UPDATE server_pools
SET in_service_count = in_service_count - 1
WHERE id = $1;

-- Insert the request ID and result into an idempotency table here.
-- Insert an outbox event here too.
COMMIT;
```

The command service can run on many machines because it is stateless. The database work is still serialized, but only for commands targeting the same pool. Different tenants and pools can use different shards and proceed independently.

The important scaling boundary is this:

> Do not serialize all users. Serialize only the commands that share an invariant.

For failures, retry serialization or deadlock errors with exponential backoff and a request deadline. Do not blindly retry every error, and do not hold a database transaction open while waiting for an LLM, an external API, or a human approval.

## The trap: a check that passes your tests

Do you really need `SERIALIZABLE` here? I tried the same check with Postgres's default isolation level. With real agents it also scored 0 of 40.

Then I wrote a deterministic test that forces the bad timing, so both checks finish before either write starts. **It broke 50 of 50 times.** The `SERIALIZABLE` version, under the same forced timing, broke 0 of 50.

The default version is not safe. Its gap is just too small to hit by luck, until the day you have enough traffic. If you test only by running agents and counting failures, you will ship this bug.

## All results

These are results from this small demo, not production failure rates. The real-agent runs measure how the model and concurrency interact. The forced-timing runs use no model and make the database race deterministic.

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

## Why I built this demo

AI agents make database concurrency easier to overlook. A model can read a correct state, spend several seconds reasoning, and then act on facts that are no longer true. I built this demo to make that failure visible and to test the fixes under both realistic and deterministic timing.

## Credit

Others have studied this problem in more depth. [EnterpriseSim](https://arxiv.org/abs/2612.01881) points out that when each tool call commits its own transaction, even `SERIALIZABLE` allows lost updates between turns. [CoAgent](https://arxiv.org/abs/2606.15376) builds concurrency control for multi-agent systems. [ATCC](https://arxiv.org/abs/2603.13906) measures how expensive it is when an agent's transaction is aborted.

**Your database can protect a transaction. It cannot protect a thought. So check the rule at the moment you write.**
