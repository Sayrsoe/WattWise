import hashlib
import json
import os
from collections import Counter
from dataclasses import asdict
from math import prod
from pathlib import Path
import unittest

from case_set import FAMILIES, SEED, case_bytes, dataset, facts_for, measured
from src.evaluation import evaluate_algorithms


class Differential(unittest.TestCase):
    def witness(self, case):
        family, jobs, witness = case["family"], case["jobs"], case["witness"]
        self.assertTrue(1 <= len(jobs) <= 4)
        self.assertEqual(len(case["rates"]), 24)
        self.assertTrue(all(type(r) is int and 0 <= r <= 8000 for r in case["rates"]))
        for job in jobs:
            self.assertIn(job["watts"], range(250, 2001, 250))
            self.assertIn(job["duration"], (1, 2, 3))
            self.assertTrue(1 <= len(job["starts"]) <= 5)
            self.assertEqual(job["starts"], sorted(set(job["starts"])))
            self.assertTrue(all(0 <= h <= 24-job["duration"] for h in job["starts"]))
        ids = tuple(j["id"] for j in jobs)
        if witness is not None:
            loads, cost = measured(case, tuple(zip(ids, witness, strict=True)))
        if family == "feasible_witness":
            self.assertTrue(all(s+j["duration"] <= t for s,j,t in zip(witness,jobs,witness[1:])))
            self.assertGreaterEqual(case["cap"], max(j["watts"] for j in jobs))
        if family == "forced_overload" or (family == "mixed_constrained" and witness is None):
            self.assertEqual(len(jobs[0]["starts"]), 1)
            self.assertEqual(jobs[0]["starts"], jobs[1]["starts"])
            self.assertLessEqual(max(j["watts"] for j in jobs), case["cap"])
            self.assertGreater(jobs[0]["watts"]+jobs[1]["watts"], case["cap"])
        if family == "flat_zero_ties":
            self.assertEqual(len(set(case["rates"])), 1)
            self.assertEqual(case["rates"][0] == 0, case["index"] % 2 == 1)
            alt = witness.copy()
            alt[0] = next(v for v in jobs[0]["starts"] if v != witness[0])
            self.assertEqual(measured(case, tuple(zip(ids, alt)))[1], cost)
        if family == "duration_boundary":
            self.assertIn(jobs[0]["duration"], (2,3))
            self.assertEqual(jobs[0]["starts"], [24-jobs[0]["duration"]])
            self.assertEqual(witness[0], witness[1])
            self.assertEqual(loads[witness[0]], case["cap"])
            self.assertIn(witness[0]-1, jobs[1]["starts"])
        if family == "mixed_constrained":
            cheap = case["rates"].index(0)
            self.assertEqual(case["rates"][cheap+1], 1)
            self.assertTrue(all(cheap in j["starts"] for j in jobs[:2]))
            self.assertEqual(witness is None, bool(case["index"] % 2))
            if witness is not None:
                self.assertTrue(all(j["starts"][-1]-j["starts"][0] > 1 for j in jobs[:2]))

    def test_seeded_500_complete_comparisons(self):
        cases = list(dataset())
        data = b"".join(map(case_bytes, cases))
        digest = hashlib.sha256(data).hexdigest()
        self.assertEqual(digest, "3fe2fb0734aa8e2432e0af982c3994faa2f5b0f7dfa24514fa73f05c0e2de0b6")
        target = os.getenv("WATTWISE_EVIDENCE")
        if target:
            out = Path(target)
            out.mkdir(parents=True, exist_ok=True)
            (out/"cases.jsonl").write_bytes(data)
            (out/"comparisons.jsonl").touch(exist_ok=False)
        totals = Counter()
        details = []
        for case in cases:
            with self.subTest(family=case["family"], index=case["index"], seed=SEED):
                self.witness(case)
                comparison = evaluate_algorithms(facts_for(case))
                results = comparison.results
                record = dict(family=case["family"], index=case["index"],
                              methods=[asdict(r) for r in results])
                details.append(record)
                if target:
                    with (out/"comparisons.jsonl").open("a", encoding="utf-8", newline="\n") as stream:
                        stream.write(json.dumps(record, separators=(",", ":")) + "\n")
                self.assertTrue(comparison.complete, record)
                expected = "OPTIMAL" if case["witness"] is not None else "INFEASIBLE"
                self.assertEqual(tuple(r.method for r in results), ("A*", "UCS", "Enumeration"))
                self.assertEqual(results[-1].metrics.leaves, prod(len(j["starts"]) for j in case["jobs"]))
                for result in results:
                    self.assertEqual(result.status, expected, record)
                    if result.schedule is None:
                        self.assertEqual(expected, "INFEASIBLE")
                    else:
                        solution = result.schedule
                        self.assertEqual(measured(case, solution.assignments), (solution.loads, solution.micro_thb))
                        self.assertEqual(solution, results[-1].schedule)
                totals[case["family"], expected] += 1
        self.assertEqual(len(details), 500)
        counts = {f:{s:totals[f,s] for s in ("OPTIMAL","INFEASIBLE")} for f in FAMILIES}
        self.assertTrue(all(sum(f.values())==100 for f in counts.values()))
        summary = dict(seed=SEED, sha256=digest, completed=sum(totals.values()), families=counts,
                       limits=dict(pops=400000,frontier=100000,seconds_per_evaluation=10,oracle_tuples=10000))
        if target:
            (out/"summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        print(json.dumps(summary, sort_keys=True))
