"""One trial: two agents, two servers, then count what is left."""
import time
from concurrent.futures import ThreadPoolExecutor

from .agent import run_agent
from .designs import DESIGNS

NAMES = ("web-1", "web-2")
ONE_AT_A_TIME = "one_at_a_time"  # the control: no concurrency, so only the model can break the rule
ARMS = [ONE_AT_A_TIME, *DESIGNS]


def run_both(job):
    """Run job('web-1') and job('web-2') at the same time. An error in either one is raised here."""
    with ThreadPoolExecutor(2) as pool:
        return list(pool.map(job, NAMES))


def run_trial(arm, db, model, watch=lambda name, step: None):
    db.reset()
    design = DESIGNS["naive" if arm == ONE_AT_A_TIME else arm]

    def job(name):
        try:
            return run_agent(name, design, db, model, watch)
        except Exception as error:  # for example, the model server timed out: keep it out of the results
            return {"name": name, "crash": repr(error)}

    start = time.time()
    agents = [job(n) for n in NAMES] if arm == ONE_AT_A_TIME else run_both(job)
    return {"arm": arm, "left": db.servers_left(), "seconds": round(time.time() - start, 2), "agents": agents}
