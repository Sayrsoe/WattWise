from dataclasses import replace
import unittest

from src.astar_optimizer import Limits, optimize, uniform_cost
from src.evaluation import evaluate_algorithms, exhaustive
from src.models import Scenario, flexible, reference


class Clock:
    """Every read returns zero until the designated read returns exactly the deadline."""
    def __init__(self, expire_at=None):
        self.reads = 0
        self.expire_at = expire_at

    def __call__(self):
        self.reads += 1
        return 10 if self.expire_at is not None and self.reads >= self.expire_at else 0


def singleton():
    return Scenario((flexible("a","A",1500,1,starts=[8]),),(1,)*24,3000)


def forced():
    one = singleton()
    first = replace(one.jobs[0],watts=2000)
    return replace(one,rows=(first,replace(first,id="b")))


class Search(unittest.TestCase):
    def test_capacity_equality_and_one_watt_over(self):
        facts = singleton()
        a, = facts.jobs
        for w,status in ((1500,"OPTIMAL"),(1501,"INFEASIBLE")):
            case = replace(facts,rows=(a,replace(a,id="b",watts=w)))
            for r in evaluate_algorithms(case).results:
                self.assertEqual(r.status,status)
                if r.schedule:
                    self.assertEqual(r.schedule.loads[8],3000)
        for r in evaluate_algorithms(replace(facts,cap=1499)).results:
            self.assertEqual(r.status,"INFEASIBLE")

    def test_multihour_overlap_and_boundary(self):
        facts = Scenario((flexible("a","A",2000,2,starts=[20]),
                          flexible("b","B",2000,2,starts=[22,21])),
                         (0,)*20+(5000,5000,3000,3000),3000)
        for r in evaluate_algorithms(facts).results:
            self.assertEqual(r.schedule.assignments,(("a",20),("b",22)))
            self.assertEqual(r.schedule.loads,(0,)*20+(2000,)*4)
            self.assertEqual(r.schedule.micro_thb,32000000)

    def test_exact_subcent_and_goal_removed(self):
        facts = Scenario((flexible("a","A",1,1,starts=[0,1]),),(2,1)+(0,)*22,1)
        for r in evaluate_algorithms(facts).results:
            self.assertEqual((r.schedule.assignments,r.schedule.micro_thb),((("a",1),),1))

    def test_ties_use_stable_job_order_and_ascending_hours(self):
        for rate in (0,4000):
            for starts in ([4,2],[2,4],[4,2,4]):
                b = flexible("b","same",10,1,starts=starts)
                facts = Scenario((b,replace(b,id="a")),(rate,)*24,10)
                for r in evaluate_algorithms(facts).results:
                    self.assertEqual(r.schedule.assignments,(("b",2),("a",4)))

    def test_fixture_metrics_and_agreement(self):
        facts,_ = reference()
        results = evaluate_algorithms(facts)
        self.assertTrue(results.complete)
        for r in results.results[:2]:
            self.assertGreater(r.metrics.pops,0)
            self.assertEqual(r.metrics.expanded,r.metrics.pops-1)
            self.assertLessEqual(r.metrics.enqueued,r.metrics.edges)
            self.assertLessEqual(r.metrics.peak,r.metrics.enqueued+1)
        self.assertEqual(results.results[2].metrics.leaves,7*6*6)


class Budgets(unittest.TestCase):
    def test_pop_limit_can_end_in_goal_or_exhaustion(self):
        for solve in (optimize,uniform_cost):
            small = solve(singleton(),_limits=Limits(pops=1))
            self.assertEqual((small.status,small.reason,small.schedule),("BUDGET_EXHAUSTED","pop",None))
            self.assertEqual((small.metrics.pops,small.metrics.enqueued),(1,1))
            ok = solve(singleton(),_limits=Limits(pops=2))
            self.assertEqual(ok.status,"OPTIMAL")
            m = ok.metrics
            self.assertEqual((m.pops,m.expanded,m.edges,m.enqueued,m.peak),(2,1,1,1,1))
        self.assertEqual(exhaustive(singleton()).metrics.leaves,1)

    def test_empty_frontier_at_exact_pop_limit_and_late_proof(self):
        for solve in (optimize,uniform_cost):
            clock = Clock()
            done = solve(forced(),_clock=clock,_limits=Limits(pops=2))
            self.assertEqual((done.status,done.metrics.pops,done.metrics.edges),("INFEASIBLE",2,2))
            late = solve(forced(),_clock=Clock(clock.reads),_limits=Limits(pops=2))
            self.assertEqual((late.status,late.reason,late.schedule),("BUDGET_EXHAUSTED","time",None))
        self.assertEqual(exhaustive(forced()).metrics.leaves,1)

    def test_frontier_including_unfinished_siblings_and_time_precedence(self):
        facts = replace(singleton(),rows=(flexible("a","A",1,1,starts=[0,1]),))
        for solve in (optimize,uniform_cost):
            clock = Clock()
            stop = solve(facts,_clock=clock,_limits=Limits(frontier=1))
            self.assertEqual((stop.reason,stop.schedule,stop.metrics.peak,stop.metrics.edges,stop.metrics.enqueued),
                             ("frontier",None,1,2,1))
            self.assertEqual(solve(facts,_limits=Limits(frontier=2)).status,"OPTIMAL")
            late = solve(facts,_clock=Clock(clock.reads-1),_limits=Limits(frontier=1))
            self.assertEqual((late.reason,late.schedule),("time",None))

    def test_clock_during_preparation_admission_and_final_verification(self):
        for solve in (optimize,uniform_cost,exhaustive):
            done_clock = Clock()
            result = solve(singleton(),_clock=done_clock)
            self.assertEqual(result.status,"OPTIMAL")
            for step in range(2,done_clock.reads+1):
                with self.subTest(method=solve.__name__,step=step):
                    late = solve(singleton(),_clock=Clock(step))
                    self.assertEqual((late.status,late.reason,late.schedule),("BUDGET_EXHAUSTED","time",None))
            last = solve(singleton(),_clock=Clock(done_clock.reads))
            count = last.metrics.leaves if solve is exhaustive else last.metrics.pops
            self.assertEqual(count,1 if solve is exhaustive else 2)
        for facts,expected in ((replace(singleton(),rows=()),"EMPTY"),
                               (replace(singleton(),rows=(flexible("a","A",1,2,23,24),)),"INFEASIBLE")):
            for solve in (optimize,uniform_cost,exhaustive):
                clock = Clock()
                self.assertEqual(solve(facts,_clock=clock).status,expected)
                self.assertEqual(solve(facts,_clock=Clock(clock.reads)).reason,"time")

    def test_shared_deadline_preserves_only_finished_methods(self):
        facts = singleton()
        counts = []
        for solve in (optimize,uniform_cost,exhaustive):
            clock = Clock()
            solve(facts,_clock=clock,_deadline=10)
            counts.append(clock.reads)
        for n in range(3):
            # One evaluation-service clock read, then each prior method in full.
            clock = Clock(1+sum(counts[:n])+counts[n])
            comparison = evaluate_algorithms(facts,_clock=clock)
            self.assertFalse(comparison.complete)
            self.assertEqual([r.status for r in comparison.results],["OPTIMAL"]*n+["BUDGET_EXHAUSTED"]*(3-n))
            for result in comparison.results[n:]:
                self.assertEqual((result.reason,result.schedule),("time",None))
        self.assertTrue(evaluate_algorithms(facts,_clock=Clock()).complete)

    def test_enumeration_exact_10000_and_11000(self):
        jobs = tuple(flexible(str(i),"A",1,1,starts=list(range(10))) for i in range(4))
        facts = Scenario(jobs,(1,)*24,4)
        result = exhaustive(facts)
        self.assertEqual((result.status,result.metrics.leaves),("OPTIMAL",10000))
        large = replace(facts,rows=jobs[:3]+(replace(jobs[-1],starts=tuple(range(11))),))
        skipped = evaluate_algorithms(large)
        self.assertFalse(skipped.complete)
        self.assertEqual([r.status for r in skipped.results],["OPTIMAL","OPTIMAL","SKIPPED_LIMIT"])
        self.assertEqual(skipped.results[-1].metrics.leaves,0)
        self.assertEqual(exhaustive(large,_clock=Clock(2)).reason,"time")
        interrupted = exhaustive(facts,_clock=Clock(50))
        self.assertGreater(interrupted.metrics.leaves,0)
        self.assertEqual((interrupted.status,interrupted.schedule),("BUDGET_EXHAUSTED",None))

    def test_shared_deadline_at_comparison_acceptance(self):
        clock = Clock()
        self.assertTrue(evaluate_algorithms(singleton(), _clock=clock).complete)
        late = evaluate_algorithms(singleton(), _clock=Clock(clock.reads))
        self.assertFalse(late.complete)
        self.assertTrue(all(r.status == "OPTIMAL" for r in late.results))

    def test_production_frontier_ceiling_with_all_24_starts(self):
        rows = tuple(flexible(str(i), "A", 1, 1) for i in range(4))
        case = Scenario(rows, (1,) * 24, 4)
        comparison = evaluate_algorithms(case)
        astar, ucs, oracle = comparison.results
        self.assertEqual(astar.schedule.micro_thb, 4)
        self.assertEqual((ucs.status, ucs.reason, ucs.schedule, ucs.metrics.peak),
                         ("BUDGET_EXHAUSTED", "frontier", None, 100000))
        self.assertEqual(oracle.status, "SKIPPED_LIMIT")
        self.assertFalse(comparison.complete)

    def test_invalid_resource_limits(self):
        for args in (dict(pops=0),dict(pops=True),dict(pops=400001),dict(frontier=0),dict(frontier=100001),
                     dict(frontier=1.0)):
            with self.assertRaises(ValueError):
                Limits(**args)
