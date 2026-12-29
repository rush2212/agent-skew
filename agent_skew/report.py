"""Turn trials into a table, and say WHY each rule was broken."""


def why_broken(trial):
    """'model'  = an agent's own latest list showed no other server up, and it acted anyway.
    'no_look' = an agent acted without looking first.
    'timing'  = every agent decided correctly from what it had read, but that was out of date."""
    for agent in trial["agents"]:
        up = None
        for step in agent["steps"]:
            if not isinstance(step, dict):  # a restart: it has forgotten everything
                up = None
            elif step.get("tool") == "list_servers":
                up = [s["name"] for s in step["result"] if s["in_service"]]
            elif step.get("tool") == "take_offline" and "ok" in step["result"]:
                if up is None:
                    return "no_look"
                if up == [step["name"]]:
                    return "model"
    return "timing"


def report(trials):
    trials = list(trials)
    arms = {}
    for t in trials:
        arms.setdefault(t["arm"], []).append(t)
    lines = [f"{'design':18} {'rule broken':>12}   {'why: timing / model':20} {'seconds':>7} {'tokens':>7} {'restarts':>8} {'crashed':>7}"]
    for arm, all_trials in arms.items():
        ok = [t for t in all_trials if not any("crash" in a for a in t["agents"])]
        why = [why_broken(t) for t in ok if t["left"] == 0]
        note = f"{why.count('timing')} / {why.count('model')}"
        if why.count("no_look"):
            note += f" (+{why.count('no_look')} did not look)"
        n = max(len(ok), 1)
        total = {k: sum(a[k] for t in ok for a in t["agents"]) for k in ("tokens", "restarts")}
        lines.append(f"{arm:18} {f'{len(why)} of {len(ok)}':>12}   {note:20} {sum(t['seconds'] for t in ok) / n:7.1f}"
                     f" {total['tokens'] / n:7.0f} {total['restarts']:8} {len(all_trials) - len(ok):7}")
    crashes = [a["crash"] for t in trials for a in t["agents"] if "crash" in a]
    if crashes:
        lines.append(f"\nCrashed trials are not counted. First error: {crashes[0]}")
    return "\n".join(lines)
