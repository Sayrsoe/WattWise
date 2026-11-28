"""Independent exhaustive search and a single, shared evaluation deadline."""
from dataclasses import dataclass
from itertools import product
from math import prod
from time import perf_counter

from .astar_optimizer import Expired, Limits, OracleMetrics, TimedRun, optimize, uniform_cost
from .models import Schedule


def exhaustive(facts, *, _clock=perf_counter, _deadline=None):
    metrics = OracleMetrics()
    run = TimedRun("Enumeration", metrics, _clock, _deadline)
    try:
        run.check()
        jobs = facts.jobs
        if not jobs:
            return run.finish("EMPTY")
        if len({j.id for j in jobs}) != len(jobs):
            raise ValueError("Enumeration requires distinct job IDs")
        if prod(len(j.starts) for j in jobs) > 10_000:
            return run.finish("SKIPPED_LIMIT", "tuple limit")
        best = None
        best_loads = None
        for starts in product(*(j.starts for j in jobs)):
            run.check()
            metrics.leaves += 1
            loads = tuple(sum(j.watts for j, s in zip(jobs, starts, strict=True) if s <= h < s+j.duration)
                          for h in range(24))
            if max(loads) <= facts.cap:
                cost = sum(load * rate for load, rate in zip(loads, facts.rates, strict=True))
                if best is None or (cost, starts) < best:
                    best, best_loads = (cost, starts), loads
        if best is None:
            return run.finish("INFEASIBLE")
        cost, starts = best
        pairs = tuple((j.id, s) for j, s in zip(jobs, starts, strict=True))
        return run.finish("OPTIMAL", schedule=Schedule(pairs, best_loads, cost))
    except Expired:
        return run.finish("BUDGET_EXHAUSTED", "time")


@dataclass(frozen=True, slots=True)
class Evaluation:
    results: tuple
    complete: bool


def evaluate_algorithms(facts, *, _clock=perf_counter, _limits=Limits()):
    deadline = _clock() + 10
    options = dict(_deadline=deadline, _clock=_clock)
    results = (optimize(facts, **options, _limits=_limits),
               uniform_cost(facts, **options, _limits=_limits),
               exhaustive(facts, **options))
    proofs = {(r.status, r.schedule) for r in results if r.status in ("OPTIMAL", "INFEASIBLE", "EMPTY")}
    if len(proofs) > 1:
        raise RuntimeError("Solver proofs disagree")
    complete = all(r.status in ("OPTIMAL", "INFEASIBLE", "EMPTY") for r in results)
    return Evaluation(results, complete and _clock() < deadline)
