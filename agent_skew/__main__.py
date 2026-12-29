"""python -m agent_skew story | race | agents | report"""
import argparse
import inspect
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import SimpleQueue

import psycopg
from dotenv import load_dotenv

from .db import Database
from .designs import DESIGNS
from .models import make_model
from .race import race
from .report import report
from .trial import ARMS, run_trial


def story(args):
    """Watch one trial, step by step."""
    print(f"\n{args.design}: {inspect.getdoc(DESIGNS[args.design]) if args.design in DESIGNS else 'One agent after the other.'}\n")
    start, lock = time.time(), threading.Lock()

    def watch(name, step):
        indent = "" if name == "web-1" else " " * 8
        with lock:
            head = f"{time.time() - start:5.1f}s {indent}[agent for {name}]"
            if isinstance(step, str):
                return print(f"{head} {step}")
            print(f"{head} thinks: {step.get('thought')}")
            print(f"       {indent}  {step.get('tool')} -> {json.dumps(step.get('result', step.get('status')))}")

    trial = run_trial(args.design, Database("story"), make_model(args.model, args.thinking), watch)
    for agent in trial["agents"]:
        if "crash" in agent:
            print(f"agent for {agent['name']} crashed: {agent['crash']}")
    print(f"\nServers left in service: {trial['left']}  ->  {'RULE BROKEN' if trial['left'] == 0 else 'rule kept'}")


def race_all(args):
    db = Database("race")
    print(f"{'design':18} {'rule broken':>12}")
    for name in DESIGNS:
        broken = [race(name, db) for _ in range(args.n)].count(0)
        print(f"{name:18} {f'{broken} of {args.n}':>12}")


def agents(args):
    """Run n trials of every design, several at a time, and save each one."""
    model = make_model(args.model, args.thinking)
    worlds = SimpleQueue()  # each worker borrows a private copy of the database
    for i in range(args.workers):
        worlds.put(Database(f"worker_{i}"))

    def job(arm):
        db = worlds.get()
        try:
            return run_trial(arm, db, model)
        finally:
            worlds.put(db)

    Path("results").mkdir(exist_ok=True)
    out = Path("results") / time.strftime(f"{args.model}_%Y%m%d_%H%M%S.jsonl")
    trials = []
    jobs = [arm for _ in range(args.n) for arm in ARMS if arm in args.only]  # mixed, so load is shared fairly
    with ThreadPoolExecutor(args.workers) as pool, out.open("x") as f:
        for trial in pool.map(job, jobs):
            trials.append(trial)
            f.write(json.dumps(trial) + "\n")
            f.flush()
    print(report(trials))
    print("saved:", out)


def main():
    load_dotenv(".env")
    parser = argparse.ArgumentParser(prog="agent_skew", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--model", choices=["real", "careful", "careless"], default="real",
                        help="real: your model from .env. careful, careless: fixed scripts, no key needed")
    shared.add_argument("--thinking", action=argparse.BooleanOptionalAction, help="Qwen thinking mode (real model only)")

    p = sub.add_parser("story", parents=[shared], help="watch one trial step by step")
    p.add_argument("design", choices=ARMS, nargs="?", default="naive")
    p.set_defaults(run=story)
    p = sub.add_parser("race", help="force the bad timing; no model")
    p.add_argument("-n", type=int, default=20)
    p.set_defaults(run=race_all)
    p = sub.add_parser("agents", parents=[shared], help="run many trials and print a table")
    p.add_argument("-n", type=int, default=5)
    p.add_argument("--workers", type=int, default=5)
    p.add_argument("--only", nargs="+", choices=ARMS, default=ARMS)
    p.set_defaults(run=agents)
    p = sub.add_parser("report", help="print the table for saved trials")
    p.add_argument("files", nargs="+")
    p.set_defaults(run=lambda a: print(report(json.loads(line) for f in a.files for line in open(f))))

    args = parser.parse_args()
    try:
        args.run(args)
    except psycopg.OperationalError as error:
        raise SystemExit(f"Cannot reach Postgres. Start it with: docker compose up -d --wait\n\n{error}")


if __name__ == "__main__":
    main()
