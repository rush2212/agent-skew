# The Database Was Correct. The AI Agent Still Broke the Rule

*A practical guide to a common concurrency bug, and how to make AI agent tools safe.*

[Source code](https://github.com/rush2212/agent-skew)

![AI agents triggering a database write-skew race](https://raw.githubusercontent.com/rush2212/agent-skew/master/medium-cover.png)

## The short version

Two AI agents were managing two web servers. Their only rule was:

> **At least one server must remain in service.**

Every database operation was transactional. The rule still failed **40 out of 40 times**.

Both agents performed the same sequence:

1. Read the current server state.
2. Think about what to do.
3. Take a different server offline.

Each agent saw two healthy servers and made a locally reasonable decision. Together, they took both servers offline. No transaction failed. No database error was raised. Both agents reported success.

Here is the main lesson:

> A database can protect the work inside a transaction. It cannot protect facts that an agent read, committed, and then carried through a long reasoning step.

The safe design is simple: let the model suggest an action, but make the tool check the rule again and do the write in the same short transaction.

### Four terms you will see

- A **transaction** is a small group of database operations that either all succeed or all fail.
- An **invariant** is a rule that must remain true, such as “at least one server is online.”
- **Write skew** happens when two workers read the same state and then make different updates that are individually valid but unsafe together.
- **Serializable** isolation makes concurrent transactions behave as if they ran one at a time. It prevents this bug only when the important read and write are in the same transaction.

## The setup

The experiment has two agents, two tools, and one PostgreSQL database:

```
Agent A ─┐
         ├──> tool call ───> PostgreSQL
Agent B ─┘
```

The agents can list servers and take a server offline. The rule, “at least one server remains in service,” is an **invariant**: a condition that must be true after every successful state change.

![Two agents create a write-skew race](https://raw.githubusercontent.com/rush2212/agent-skew/master/assets/write-skew-race.png)

*Figure 1: Each agent makes a locally safe decision, but the combined result breaks the invariant.*

## What went wrong: write skew

Here is the race in its simplest form:

```
Agent A: list_servers  -> web-1 up, web-2 up
Agent B: list_servers  -> web-1 up, web-2 up

         ... both models think ...

Agent A: take web-1 offline   -> ok
Agent B: take web-2 offline   -> ok

Result: 0 servers in service
```

This is **write skew**. Two workers read the same state and then write to different rows. Each write is valid by itself. The problem appears only when we look at both writes together.

In ordinary application code, the gap between the read and the write may last only a few milliseconds. An AI agent may spend seconds thinking, calling other tools, or writing a response. The gap is much larger, so the race is much easier to reproduce.

## Why the first fixes do not solve it

### 1. Row versions protect rows, not multi-row rules

Optimistic locking is often the first fix. Add a version number to each row, and update the row only if that number has not changed:

```sql
UPDATE servers
SET in_service = false, version = version + 1
WHERE name = 'web-1' AND version = 1;
```

This stops two workers from overwriting the **same** row. It does not stop two workers from updating **different** rows in a way that breaks a rule across the whole set.

Both version checks pass because Agent A changes `web-1` and Agent B changes `web-2`.

**Result: 40 of 40 runs broke the rule.**

### 2. `SERIALIZABLE` on each tool call uses the wrong boundary

`SERIALIZABLE` is PostgreSQL’s strictest standard isolation level. It can detect this conflict, but only when the read and write are part of the same transaction.

A typical agent interaction looks like this:

```
transaction 1: read the servers    COMMIT
               (the model thinks)
transaction 2: update one server   COMMIT
```

![The model thinks between independent transactions](https://raw.githubusercontent.com/rush2212/agent-skew/master/assets/transaction-boundary.png)

*Figure 2: `SERIALIZABLE` cannot protect a read that was committed before the model made its decision.*

When the write arrives, the first transaction is already over. PostgreSQL sees two unrelated transactions. The agent knows the calls are connected, but the database does not.

![Tool context versus database transaction context](https://raw.githubusercontent.com/rush2212/agent-skew/master/assets/tool-context-vs-db-context.png)

*Figure 3: The agent context spans multiple tool calls, while each database transaction ends at `COMMIT`.*

**Result: 40 of 40 runs broke the rule.** The isolation level was strong, but the transaction ended too early.

### 3. Keeping the transaction open fixes timing, but not bad decisions

The next experiment kept the read and write inside one `SERIALIZABLE` transaction. PostgreSQL saw the conflict and stopped one transaction. That agent then restarted with fresh data.

This fixed the stale-read race, but the rule still failed **27 times in 40 runs**.

The logs explained why. After restarting, an agent saw correct, current data and still made a bad decision:

> “Web-2 is currently in service, and web-1 is not. I can safely take web-2 offline as the rule requires at least one server to be in service, and web-1 is already offline.”

The database did its job. The model misunderstood the rule and chose the unsafe action.

To separate concurrency from model judgment, I ran the agents one after another. The rule still broke in 27 of 40 trials.

So there are two different problems:

- **Timing failure:** the agent acts on facts that are no longer current.
- **Judgment failure:** the agent has current facts but chooses an unsafe action.

Transactions can solve the first problem. They cannot guarantee that a model will understand a safety rule correctly.

## A smarter model helps, but it is not the safety mechanism

The model was Qwen3-32B with thinking mode off. I enabled thinking and ran 20 trials for each case:

```
                              thinking off    thinking on
One agent after the other     27/40 broken     0/20 broken
Both agents together          40/40 broken    16/20 broken
```

In this experiment, thinking removed the model’s judgment errors when the agents ran one after another. It did not fix the timing problem. More reasoning cannot make an old observation current again.

It was also about five times slower when the agents took turns: 51 seconds instead of 10.

The model can decide *what it wants to do*. The tool should decide whether the action is allowed.

## The fix: check and write together

Let the model think outside the transaction. When it asks to change data, make the tool check the rule immediately before the write:

```python
def take_offline(name):
    for _ in range(5):
        try:
            with conn.transaction():   # conn uses SERIALIZABLE
                others = conn.execute(
                    "SELECT count(*) FROM servers "
                    "WHERE in_service AND name <> %s", (name,)
                ).fetchone()[0]

                if others == 0:
                    return "refused: this is the last server in service"

                conn.execute(
                    "UPDATE servers SET in_service = false "
                    "WHERE name = %s", (name,)
                )

            return "ok"
        except SerializationFailure:
            continue  # retry the check and the write together

    return "conflict, try again"
```

The exact SQL and retry count may be different in a real system. The important part is the boundary:

> **The final read, the rule check, and the state change happen in one authoritative transaction.**

![The safe check-and-write pattern](https://raw.githubusercontent.com/rush2212/agent-skew/master/assets/safe-check-and-write.png)

*Figure 4: The tool rechecks the invariant immediately before writing.*

This solves both problems:

- Old model context does not matter because the tool reads the current state again.
- A bad model decision does not matter because the tool can refuse the action.
- A serialization retry is safe because it repeats the check, not just the write.

**Result: 0 of 40 runs broke the rule.** One server was taken offline; the competing action was rejected.

Retrying is also cheap. It repeats a small database operation, not an entire conversation with a model.

## How to use this in production

The demo has two agents and two rows. A production system may have millions of users and thousands of commands arriving at once. The same rule still applies: every invariant needs a clear owner and one trusted path for changes.

![Production system design](https://raw.githubusercontent.com/rush2212/agent-skew/master/assets/production-system-design.png)

*Figure 5: Scale everything around the invariant. Keep the final check and write on one authoritative path.*

![Detailed production architecture for invariant-safe agents](https://raw.githubusercontent.com/rush2212/agent-skew/master/assets/production-system-design-detailed.png)

*Figure 6: The slow LLM path is separated from the fast command path. Only the invariant command service can mutate protected state.*

![Production request lifecycle](https://raw.githubusercontent.com/rush2212/agent-skew/master/assets/production-request-lifecycle.png)

*Figure 7: Duplicate requests return their saved result; serialization conflicts retry with backoff.*

### A practical production design

1. **Keep the model outside the transaction.** It can think, call read-only APIs, or wait as long as it needs.
2. **Send changes to a command service.** This service authenticates the request, validates the input, applies rate limits, and owns the business rule.
3. **Choose the smallest scope for the rule.** This might be a tenant, server pool, account, or reservation group.
4. **Create one summary row per scope.** Lock or update that row as one operation. This makes only conflicting commands wait for each other.
5. **Make retries safe.** Store the request ID and result with the state change. A duplicate request returns the original result instead of doing the action twice. This is called **idempotency**.
6. **Use an outbox for follow-up work.** Save a small event in the same transaction. Background workers can then send notifications, update analytics, or clear caches.
7. **Use replicas and caches for display only.** They may be slightly out of date. The primary database must perform the final safety check.

![Database schema for an invariant-safe command](https://raw.githubusercontent.com/rush2212/agent-skew/master/assets/database-invariant-schema.png)

*Figure 8: The pool aggregate row is locked while the server, idempotency record, and outbox event are updated.*

For example, instead of counting every server on every request, keep the count on an aggregate row for each server pool:

```sql
BEGIN;

-- Lock one aggregate row for this pool, not the whole database.
SELECT in_service_count
FROM server_pools
WHERE id = $1
FOR UPDATE;

-- In application code: if count <= 1, refuse and ROLLBACK.
-- Otherwise update the selected server in this same transaction.
UPDATE servers
SET in_service = false
WHERE pool_id = $1
  AND name = $2
  AND in_service = true
RETURNING id;

-- Only decrement when the UPDATE returned one row.
UPDATE server_pools
SET in_service_count = in_service_count - 1
WHERE id = $1;

-- Insert the request ID and result here.
-- Insert an outbox event here too.
COMMIT;
```

The command service can run on many machines because it does not keep important state in its own memory. The database only makes commands for the same pool wait for each other. Different tenants and pools can use different shards and run independently.

The scaling boundary is the invariant:

> **Do not serialize all users. Serialize only the commands that share a rule.**

If a serialization or deadlock error occurs, retry with exponential backoff and a deadline. Do not retry every error. Never keep a database transaction open while waiting for an LLM, an external API, or human approval.

## How to test for the bug

A test that passes only because the race did not happen is not a concurrency test.

With PostgreSQL’s default isolation level, the real-agent version also scored 0 failures in 40 runs. That result looked safe until I forced the timing: both agents completed their reads before either agent performed a write.

Under that deterministic schedule:

- The default isolation level broke the rule **50 of 50 times**.
- The `SERIALIZABLE` version broke the rule **0 of 50 times**.

The default version was not safe. Its race window was simply harder to hit by chance. If you only run agents and count failures, you may ship the bug.

## Results

These are results from this small demo, not production failure rates. Real-agent runs measure the interaction between the model and concurrency. Forced-timing runs use no model and make the database race deterministic.

```
Design                              Real agents   Forced timing
Separate transactions                  40/40          50/50
Row versions                           40/40          50/50
SERIALIZABLE on each call              40/40          50/50
One long SERIALIZABLE transaction      27/40           0/50
Check in tool, default isolation         0/40          50/50
Check in tool, SERIALIZABLE              0/40           0/50

(times the rule was broken)
```

## A checklist for your agents

Before giving an agent permission to change shared state, ask:

1. **What must always be true?** Write the invariant in one sentence.
2. **Does the rule cover more than one row or object?** Examples include “at least one,” “no more than,” and “the total must stay under a limit.”
3. **Where is the final check?** It belongs in the change tool, not only in the system prompt.
4. **Are the check and write atomic?** They must run in one short transaction or another operation that makes them succeed or fail together.
5. **What happens when the action is refused?** Return a clear, structured result the agent can understand.
6. **Can retries duplicate the action?** Use an idempotency key and save the result with the state change.
7. **Have you forced the bad timing?** Schedule competing reads before competing writes. Luck is not a test.

## Limits

This is a small demonstration: one model, one prompt, one rule, and two agents started at the same moment. That setup makes a clash likely, so 40 of 40 is not a production failure rate. Other models may make different judgment errors.

The forced-timing results do not depend on a model. They demonstrate the database race directly.

The pattern also requires a system you control. If a tool calls an external API that cannot perform the check and write as one atomic operation, this exact approach is not available. In that case, move the invariant into a service or database that can make the authoritative decision.

## The takeaway

AI agents make a familiar concurrency bug easier to trigger and harder to notice. A model can read a correct state, spend seconds reasoning, and then act on facts that are no longer true. It can also have current facts and still choose incorrectly.

The database should not trust the state remembered by the model. The change tool should verify the invariant at the moment it writes.

> **Your database can protect a transaction. It cannot protect a thought. Check the rule where the write happens.**

## Credit

Others have studied related problems in more depth. [EnterpriseSim](https://arxiv.org/abs/2612.01881) discusses how per-tool-call transactions can allow unsafe gaps between agent turns. [CoAgent](https://arxiv.org/abs/2606.15376) explores concurrency control for multi-agent systems. [ATCC](https://arxiv.org/abs/2603.13906) measures the cost of aborting an agent transaction.
