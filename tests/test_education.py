from dataclasses import replace
import unittest

from case_set import dataset, facts_for, measured
from src.astar_optimizer import Limits, optimize, uniform_cost
from src.evaluation import exhaustive
from src.knowledge import Evidence, Rule, RULES, backward, forward, observations
from src.models import Scenario, fixed, flexible, reference
from src.search_lab import METHODS, benchmark, cost_bounds, experiment


class Inference(unittest.TestCase):
    def test_multiple_hops_and_alternative_proofs(self):
        row=fixed("ac","Study AC",1200,8,"air_conditioner")
        f=Scenario((row,),(4000,)*24,3000)
        base=observations(f,(),row,{})
        memory,trace=forward(base)
        proof=backward("review usage",base)
        self.assertTrue(memory["review usage"].value)
        self.assertEqual(proof.status,"supported")
        self.assertEqual(sum(p.status=="supported" for p in proof.children),2)
        self.assertEqual(sum(t.added for t in trace if t.conclusion=="review usage"),1)
        self.assertEqual(trace,forward(base)[1])
        for goal,ev in memory.items():
            self.assertEqual(backward(goal,base).status,"supported" if ev.value else "contradicted")

    def test_no_match_cycle_and_alternative_seed(self):
        rules=(Rule("1","b",(("a",),)),Rule("2","a",(("b",),("seed",))))
        self.assertFalse(forward({},rules)[1])
        self.assertEqual(backward("b",{},rules).status,"unknown")
        self.assertEqual(backward("b",{},rules[:1]+(Rule("3","a",(("b",),)),)).status,"unsupported")
        seed={"seed":Evidence(True,"input","test")}
        memory,trace=forward(seed,rules)
        self.assertEqual(set(memory),{"seed","a","b"})
        self.assertEqual(len(trace),3)
        self.assertEqual(backward("b",seed,rules).status,"supported")

    def test_missing_contradicted_and_row_isolation(self):
        f,entries=reference();a,b=f.rows[:2]
        answers={(a.id,"timing is negotiable"):False}
        x=observations(f,entries,a,answers)
        y=observations(f,entries,b,answers)
        self.assertEqual(backward("timing is negotiable",x).status,"contradicted")
        self.assertEqual(backward("review timing",x).status,"unsupported")
        q=backward("review timing",y)
        self.assertEqual((q.status,q.questions),("unknown",("timing is negotiable",)))
        self.assertFalse(backward("explain modeled shift",y).questions)

    def test_optimizer_provenance_is_current_verified_only(self):
        f,entries=reference(); result=optimize(f)
        facts=observations(f,entries,f.jobs[0],{},(2,result),2)
        self.assertEqual(facts["optimal run verified"].source,"optimizer")
        self.assertEqual(backward("explain modeled shift",facts).status,"supported")
        for tag in (None,(1,result),(2,replace(result,status="BUDGET_EXHAUSTED",schedule=None))):
            self.assertNotIn("optimal run verified",observations(f,entries,f.jobs[0],{},tag,2))
        self.assertNotIn("original start differs",observations(f,(),f.jobs[0],{},(2,result),2))
        with self.assertRaises(ValueError):
            observations(f,entries,f.jobs[0],{},(2,replace(result,schedule=replace(result.schedule,micro_thb=0))),2)


class SearchLab(unittest.TestCase):
    def test_differential_50_varied_cases_and_canonical_ties(self):
        for i,case in enumerate(dataset()):
            if i%10:continue
            f=facts_for(case);oracle=exhaustive(f)
            for name,solve in (("A*",optimize),("UCS",uniform_cost)):
                run=experiment(f,name,limit=12)
                prod=solve(f)
                self.assertEqual((run.result.status,run.result.schedule),(oracle.status,oracle.schedule))
                self.assertEqual(run.result.metrics,prod.metrics)
                self.assertEqual(run.result.schedule,prod.schedule)
                if prod.schedule:
                    self.assertEqual(measured(case,prod.schedule.assignments),(prod.schedule.loads,prod.schedule.micro_thb))
            for method in METHODS[2:]:
                r=experiment(f,method,trace=False).result
                if oracle.schedule:
                    self.assertEqual(r.status,"FEASIBLE")
                    self.assertEqual(measured(case,r.schedule.assignments),(r.schedule.loads,r.schedule.micro_thb))
                else:self.assertEqual(r.status,"INFEASIBLE")

    def test_trace_events_reconstruct_open_and_goal(self):
        f,_=reference()
        run=experiment(f)
        self.assertEqual(run.result.schedule.micro_thb,12600000)
        self.assertEqual(run.path,((),(22,),(22,22),(22,22,23)))
        heap={}
        for i,e in enumerate(run.events):
            order=lambda:tuple(sorted(heap.items(),key=lambda x:(x[1],x[0]))[:30])
            self.assertEqual(e.seq,i+1)
            self.assertEqual(e.before,order())
            if e.kind=="generated":heap[e.prefix]=e.priority
            elif e.kind=="popped":
                self.assertEqual(order()[0][0],e.prefix);del heap[e.prefix]
            elif e.kind=="rejected":self.assertIn("exceeds",e.detail)
            self.assertEqual(e.after,order())
            self.assertEqual(e.size,len(heap))
            self.assertEqual(e.priority,e.g+e.h)
        self.assertIn("rejected",[e.kind for e in run.events])
        short=experiment(f,limit=2)
        self.assertGreater(short.omitted,0)
        self.assertEqual(short.result.schedule,run.result.schedule)
        self.assertEqual(short.path,run.path)

    def test_heuristic_bounds_every_completable_prefix(self):
        from itertools import product
        f,_=reference()
        tables,suffix=cost_bounds(f)
        for depth in range(len(f.jobs)+1):
            for starts in product(*(j.starts for j in f.jobs[:depth])):
                remaining=[]
                for tail in product(*(j.starts for j in f.jobs[depth:])):
                    loads=[sum(j.watts for j,s in zip(f.jobs,starts+tail) if s<=h<s+j.duration) for h in range(24)]
                    if max(loads)<=f.cap:
                        remaining.append(sum(tables[i][h] for i,h in enumerate(tail,depth)))
                if remaining:self.assertLessEqual(suffix[depth],min(remaining))
                if depth<len(tables):self.assertTrue(all(suffix[depth]<=c+suffix[depth+1] for c in tables[depth].values()))
        h0=experiment(f,heuristic="H0")
        self.assertTrue(all(e.h==0 for e in h0.events))
        self.assertEqual(h0.result.metrics,uniform_cost(f).metrics)

    def test_first_feasible_counterexample_and_special_states(self):
        f,_=reference();results=benchmark(f)
        for r in results[3:]:
            self.assertEqual(r.status,"FEASIBLE")
            self.assertGreater(r.schedule.micro_thb,results[2].schedule.micro_thb)
        for method in METHODS:
            for rate in (0,4000):
                flat=replace(f,rates=(rate,)*24)
                self.assertEqual(experiment(flat,method).result.schedule.micro_thb,4200*rate)
            self.assertEqual(experiment(replace(f,rows=()),method).result.status,"EMPTY")
            self.assertEqual(experiment(replace(f,cap=500),method).result.status,"INFEASIBLE")
            self.assertEqual(experiment(f,method,_limits=Limits(pops=1)).result.reason,"pop")
            self.assertEqual(experiment(f,method,_limits=Limits(frontier=1)).result.reason,"frontier")
            self.assertEqual(experiment(f,method,_deadline=0).result.reason,"time")
        tick=iter([0,10]+[11]*200)
        self.assertTrue(all(r.reason=="time" for r in benchmark(f,_clock=lambda:next(tick))))
