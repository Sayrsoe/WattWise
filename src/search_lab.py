"""Instrumented scheduling experiments. Production solvers remain separate."""
from dataclasses import dataclass
from heapq import heappop, heappush
from time import perf_counter

from .astar_optimizer import Expired, HeapMetrics, Limits, TimedRun, optimize, uniform_cost
from .evaluation import exhaustive
from .models import schedule_for

METHODS = ("A*", "UCS", "BFS", "DFS", "GBFS")


def cost_bounds(facts):
    tables = tuple({h:j.watts*sum(facts.rates[h:h+j.duration]) for h in j.starts} for j in facts.jobs)
    suffix = [0]*(len(tables)+1)
    for i in reversed(range(len(tables))):
        if not tables[i]:
            raise ValueError("No permissible start; the problem is infeasible")
        suffix[i] = min(tables[i].values())+suffix[i+1]
    return tables, tuple(suffix)


def open_head(heap):
    """Next 30 in actual removal order, without copying the entire heap."""
    if not heap:
        return ()
    pending = [(heap[0],0)]
    result = []
    while pending and len(result)<30:
        (priority, prefix, _), i = heappop(pending)
        result.append((prefix,priority))
        for child in (2*i+1,2*i+2):
            if child < len(heap):
                heappush(pending,(heap[child],child))
    return tuple(result)


@dataclass(frozen=True)
class Event:
    seq: int
    kind: str
    prefix: tuple
    g: int
    h: int
    priority: int
    before: tuple
    after: tuple
    size: int
    pops: int
    expanded: int
    detail: str = ""

    @property
    def parent(self):
        return self.prefix[:-1] if self.prefix else None


@dataclass(frozen=True)
class Experiment:
    result: object
    events: tuple
    omitted: int
    path: tuple


def experiment(facts, method="A*", heuristic="H1", *, trace=True, limit=500,
               _limits=Limits(), _deadline=None, _clock=perf_counter):
    if method not in METHODS or heuristic not in ("H0","H1") or not 0<=limit<=500:
        raise ValueError("Unknown method, heuristic or trace size")
    metrics = HeapMetrics()
    run = TimedRun(method, metrics, _clock, _deadline)
    heap, events = [], []
    count = 0

    def scores(prefix, g):
        depth = len(prefix)
        h = suffix[depth] if heuristic=="H1" and method in ("A*","GBFS") else 0
        priorities = {"A*":g+h, "UCS":g, "GBFS":h, "BFS":depth, "DFS":-depth}
        return h, priorities[method]

    def snapshot():
        return open_head(heap) if trace and count<limit else ()

    def event(kind,prefix,g,before,detail=""):
        nonlocal count
        if not trace:
            return
        if count<limit:
            h, priority = scores(prefix,g)
            events.append(Event(count+1,kind,prefix,g,h,priority,before,open_head(heap),
                                len(heap),metrics.pops,metrics.expanded,detail))
        count += 1

    def finish(status,reason=None,schedule=None):
        path = ()
        if schedule:
            starts=tuple(h for _,h in schedule.assignments)
            path=tuple(starts[:i] for i in range(len(starts)+1))
        result=run.finish(status,reason,schedule)
        return Experiment(result,tuple(events),max(0,count-len(events)),path if result.schedule else ())

    try:
        run.check()
        jobs = facts.jobs
        if not jobs:
            return finish("EMPTY")
        if any(not job.starts for job in jobs):
            return finish("INFEASIBLE","A job has no allowed start")
        tables,suffix = cost_bounds(facts)
        run.check()
        heap.append((scores((),0)[1],(),0))
        metrics.peak=1
        event("generated",(),0,(),"Root")
        while heap:
            run.check()
            if metrics.pops==_limits.pops:
                return finish("BUDGET_EXHAUSTED","pop")
            before=snapshot()
            _,prefix,g=heappop(heap)
            metrics.pops+=1
            event("popped",prefix,g,before)
            if len(prefix)==len(jobs):
                schedule=schedule_for(facts,prefix)
                if g!=schedule.micro_thb:
                    raise RuntimeError("Charge reconstruction mismatch")
                return finish("OPTIMAL" if method in ("A*","UCS") else "FEASIBLE",schedule=schedule)
            metrics.expanded+=1
            event("expanded",prefix,g,snapshot())
            loads=[0]*24
            for j,start in zip(jobs,prefix):
                for hour in range(start,start+j.duration):
                    loads[hour]+=j.watts
            j=jobs[len(prefix)]
            for start,cost in tables[len(prefix)].items():
                run.check()
                metrics.edges+=1
                child=prefix+(start,)
                spent=g+cost
                before=snapshot()
                bad=next((h for h in range(start,start+j.duration) if loads[h]+j.watts>facts.cap),None)
                if bad is not None:
                    event("rejected",child,spent,before,f"Hour {bad}: {loads[bad]+j.watts} W exceeds {facts.cap} W")
                    continue
                run.check()
                if len(heap)==_limits.frontier:
                    return finish("BUDGET_EXHAUSTED","frontier")
                heappush(heap,(scores(child,spent)[1],child,spent))
                metrics.enqueued+=1
                metrics.peak=max(metrics.peak,len(heap))
                event("generated",child,spent,before)
        return finish("INFEASIBLE")
    except Expired:
        return finish("BUDGET_EXHAUSTED","time")


def benchmark(facts, *, _clock=perf_counter):
    deadline=_clock()+10
    opts=dict(_deadline=deadline,_clock=_clock)
    result=[optimize(facts,**opts),uniform_cost(facts,**opts),exhaustive(facts,**opts)]
    result.extend(experiment(facts,m,trace=False,**opts).result for m in ("BFS","DFS","GBFS"))
    return tuple(result)
