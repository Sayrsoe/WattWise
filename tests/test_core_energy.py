from dataclasses import replace
import unittest

from src.astar_optimizer import Limits, optimize
from src.calculator import calculate, compare, decimal_text, estimate_energy
from src.models import Scenario, evaluate_baseline, fixed, flexible, reference
from src.rule_engine import evaluate_rules


class Calculator(unittest.TestCase):
    def test_fixed_fractional_and_mixed(self):
        row = fixed("ac","Air conditioner",1200,8,"air_conditioner")
        facts = Scenario((row,), (0,)*24, 1)
        rows, total = calculate(facts)
        self.assertEqual(estimate_energy([row], 30, 4000), (rows,total))
        self.assertEqual(rows,(("ac",total),))
        self.assertEqual((total.daily_micro_kwh,total.monthly_micro_kwh),(9600000,288000000))
        self.assertEqual((total.daily_nano_thb,total.monthly_nano_thb),(38400000000,1152000000000))
        self.assertEqual(calculate(replace(facts,rows=(replace(row,milli_hours=8125),)))[1].daily_micro_kwh,9750000)
        facts = replace(facts,rows=(*facts.rows,flexible("w","W",1000,2)))
        both = calculate(facts)[1]
        self.assertEqual((both.daily_micro_kwh,both.monthly_micro_kwh,both.monthly_nano_thb),
                         (11600000,348000000,1392000000000))
        self.assertEqual(decimal_text(both.monthly_nano_thb,10**9,2),"1392.00")

    def test_aggregate_before_rounding_days_zero_and_half_up(self):
        row = fixed("r","lamp",1,"0.500")
        facts = Scenario((row,), (0,)*24, 1, 10_000)
        total = calculate(facts)[1]
        self.assertEqual(decimal_text(total.daily_nano_thb,10**9,2),"0.01")
        self.assertEqual(decimal_text(total.monthly_nano_thb,10**9,2),"0.15")
        for d in (1,31):
            total = calculate(replace(facts,rows=(row,replace(row,id="b")),days=d))[1]
            self.assertEqual(decimal_text(total.daily_nano_thb,10**9,2),"0.01")
            self.assertEqual(total.monthly_nano_thb,10_000_000*d)
        for rows in ((),(replace(row,milli_hours=0),)):
            self.assertEqual(calculate(replace(facts,rows=rows))[1].daily_micro_kwh,0)
        self.assertEqual(decimal_text(1,10**6,6),"0.000001")

    def test_sample_exact_loads_and_savings(self):
        facts, entries = reference()
        result = optimize(facts)
        c = compare(facts,entries,result)
        self.assertEqual(c.optimized.assignments,(("washer",22),("dishwasher",22),("heater",23)))
        self.assertEqual(c.optimized.loads,(0,)*22+(2200,2000))
        self.assertEqual((c.baseline.watt_hours,c.optimized.watt_hours),(4200,4200))
        self.assertEqual((c.baseline.micro_thb,c.optimized.micro_thb,c.difference_micro_thb,c.percentage_text),
                         (25400000,12600000,12800000,"50.4"))
        alt = evaluate_baseline(facts,(("washer",22),("dishwasher",23),("heater",22))).schedule
        self.assertEqual((alt.micro_thb,alt.loads[22]),(12600000,3000))

    def test_flat_zero_invalid_empty_and_unproven_comparisons(self):
        sample, entries = reference()
        for rate,charge,pct in ((4000,16800000,"0.0"),(0,0,None)):
            facts = replace(sample,rates=(rate,)*24)
            opt = optimize(facts)
            c = compare(facts,entries,opt)
            self.assertEqual((c.baseline.micro_thb,c.optimized.micro_thb,c.difference_micro_thb,c.percentage_text),
                             (charge,charge,0,pct))
            self.assertIsNone(compare(facts,entries[:2],opt))
        interrupted = optimize(sample,_limits=Limits(pops=1))
        self.assertIsNone(compare(sample,entries,interrupted))
        with self.assertRaises(RuntimeError):
            compare(sample,entries,replace(interrupted,status="INFEASIBLE"))
        with self.assertRaises(RuntimeError):
            compare(sample,(("washer",22),("dishwasher",22),("heater",23)),
                    replace(optimize(sample),schedule=evaluate_baseline(sample,entries).schedule))
        for rows in ((),(fixed("h","Heater",2000,2),)):
            facts = replace(sample,rows=rows)
            self.assertEqual(optimize(facts).status,"EMPTY")
            self.assertIsNone(compare(facts,None,optimize(facts)))
            self.assertEqual(bool(evaluate_rules(facts)),bool(rows))


class Rules(unittest.TestCase):
    def codes(self,row):
        return [r.rule_id for r in evaluate_rules(Scenario((row,),(0,)*24,1))]

    def test_r02_running_power_threshold(self):
        for w in (1999,2000,2001):
            self.assertEqual("R02" in self.codes(fixed("r","A",w,0)),w>=2000)

    def test_r03_category_runtime_threshold(self):
        for h,expected in (("5.999",False),("6",False),("6.001",True)):
            self.assertEqual("R03" in self.codes(fixed("r","A",1,h,"air_conditioner")),expected)
            self.assertNotIn("R03",self.codes(fixed("r","A",1,h)))

    def test_r04_exact_energy_threshold(self):
        for h,expected in (("1.999",False),("2",True),("2.001",True)):
            self.assertEqual("R04" in self.codes(fixed("r","A",1000,h)),expected)

    def test_r05_standby_threshold(self):
        for h,expected in (("11.999",False),("12",True),("12.001",True)):
            self.assertEqual("R05" in self.codes(fixed("r","A",1,h,"standby")),expected)
            self.assertNotIn("R05",self.codes(fixed("r","A",1,h)))

    def test_r01_individual_before_competition_and_order(self):
        a = flexible("a","same",2000,2,starts=[0,2])
        b = replace(a,id="b")
        facts = Scenario((a,b),(2,1,0,0)+(5,)*20,2000)
        entries = (("a",0),("b",0))
        rules = evaluate_rules(facts,entries)
        self.assertIsNone(evaluate_baseline(facts,entries).schedule)
        self.assertEqual([(r.row_id,r.rule_id) for r in rules],
                         [(key,rule) for key in ("a","b") for rule in ("R01","R02","R04")])
        self.assertTrue(all(r.fact and r.reason and r.recommendation for r in rules))
        self.assertIn("6000",rules[0].fact)
        self.assertIn("hour 2",rules[0].fact)
        for changed,rel in ((facts,None),(facts,(("a",1),)),(facts,(("a",2),)),
                            (replace(facts,cap=1999),entries),(replace(facts,rates=(5,)*24),entries),
                            (facts,(("a",0),("a",0)))):
            self.assertNotIn("R01",[r.rule_id for r in evaluate_rules(changed,rel)])
        self.assertIn("R05",self.codes(flexible("r","A",1,12,category="standby")))
        self.assertIn("R03",self.codes(flexible("r","A",1,7,category="air_conditioner")))
