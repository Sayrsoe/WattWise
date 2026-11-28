"""Bounded best-first search. Each prefix has exactly one parent; no closed set is needed."""
from dataclasses import dataclass
from heapq import heappop, heappush
from time import perf_counter

from .models import Schedule, bounded, schedule_for


@dataclass(frozen=True, slots=True)
class Limits:
    pops: int = 400_000
    frontier: int = 100_000

    def __post_init__(self):
        bounded(self.pops, 1, 400_000, "pop limit")
        bounded(self.frontier, 1, 100_000, "frontier limit")


@dataclass(slots=True)
class HeapMetrics:
    pops: int = 0
    expanded: int = 0
    edges: int = 0
    enqueued: int = 0
    peak: int = 0


@dataclass(slots=True)
class OracleMetrics:
    leaves: int = 0


@dataclass(frozen=True, slots=True)
class Result:
    method: str
    status: str
    reason: str | None
    schedule: Schedule | None
    metrics: HeapMetrics | OracleMetrics
    elapsed_seconds: float


class Expired(Exception):
    pass


class TimedRun:
    def __init__(self, method, metrics, clock, deadline):
        self.method = method
        self.metrics = metrics
        self.clock = clock
        self.start = clock()
        self.deadline = min(self.start + 10, deadline) if deadline is not None else self.start + 10

    def check(self):
        if self.clock() >= self.deadline:
            raise Expired

    def finish(self, status, reason=None, schedule=None):
        now = self.clock()
        if now >= self.deadline:
            status, reason, schedule = "BUDGET_EXHAUSTED", "time", None
        return Result(self.method, status, reason, schedule, self.metrics, now-self.start)


def _search(facts, method, deadline, clock, limits):
    metrics = HeapMetrics()
    run = TimedRun(method, metrics, clock, deadline)
    try:
        run.check()
        jobs = facts.jobs
        if not jobs:
            return run.finish("EMPTY")
        if any(not j.starts for j in jobs):
            return run.finish("INFEASIBLE")
        costs = []
        for job in jobs:
            table = {}
            for hour in job.starts:
                run.check()
                table[hour] = job.watts * sum(facts.rates[hour:hour+job.duration])
            costs.append(table)
        # Ignoring competition relaxes capacity. Each edge costs at least its
        # own independent minimum, so this suffix is consistent and admissible.
        suffix = [0] * (len(jobs) + 1)
        if method == "A*":
            for i in reversed(range(len(jobs))):
                suffix[i] = min(costs[i].values()) + suffix[i+1]
        heap = [(suffix[0], (), 0)]
        metrics.peak = 1
        while heap:
            run.check()
            if metrics.pops == limits.pops:
                return run.finish("BUDGET_EXHAUSTED", "pop")
            _, prefix, spent = heappop(heap)
            metrics.pops += 1
            depth = len(prefix)
            if depth == len(jobs):
                schedule = schedule_for(facts, prefix)
                if spent != schedule.micro_thb:
                    raise RuntimeError("Search cost failed reconstruction")
                return run.finish("OPTIMAL", schedule=schedule)
            metrics.expanded += 1
            loads = [0] * 24
            for job, start in zip(jobs, prefix):
                for h in range(start, start + job.duration):
                    loads[h] += job.watts
            job = jobs[depth]
            for hour, cost in costs[depth].items():
                run.check()
                metrics.edges += 1
                if any(loads[h]+job.watts > facts.cap for h in range(hour, hour+job.duration)):
                    continue
                run.check()
                if len(heap) == limits.frontier:
                    return run.finish("BUDGET_EXHAUSTED", "frontier")
                new_cost = spent + cost
                heappush(heap, (new_cost + suffix[depth+1], prefix + (hour,), new_cost))
                metrics.enqueued += 1
                metrics.peak = max(metrics.peak, len(heap))
        return run.finish("INFEASIBLE")
    except Expired:
        return run.finish("BUDGET_EXHAUSTED", "time")


def optimize(facts, *, _deadline=None, _clock=perf_counter, _limits=Limits()):
    return _search(facts, "A*", _deadline, _clock, _limits)


def uniform_cost(facts, *, _deadline=None, _clock=perf_counter, _limits=Limits()):
    return _search(facts, "UCS", _deadline, _clock, _limits)
