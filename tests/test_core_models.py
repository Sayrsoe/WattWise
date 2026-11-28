from dataclasses import replace
import unittest

from src.models import SessionIds, Row, Scenario, evaluate_baseline, fixed, flexible, reference, scenario
from src.astar_optimizer import optimize

TARIFFS = tuple((i, "4.123") for i in range(24))


class Inputs(unittest.TestCase):
    def test_session_ids_survive_edits_and_reset_namespaces(self):
        first, second = SessionIds(), SessionIds()
        a = fixed(first.new(), "same", 1, 0)
        b = fixed(first.new(), "same", 2, 0)
        self.assertEqual(replace(a, watts=2).id, a.id)
        self.assertEqual(len({a.id, b.id, second.new()}), 3)

    def test_decimal_and_integer_transport(self):
        facts = scenario([fixed("r", "  พัดลม  ", "00020", " 8.125 ")],
                         TARIFFS[::-1], "100000", "0.001", "31")
        self.assertEqual((facts.rows[0].name, facts.rows[0].watts, facts.rows[0].milli_hours),
                         ("พัดลม", 20, 8125))
        self.assertEqual((facts.cap, facts.rates, facts.flat_rate, facts.days), (100000, (4123,)*24, 1, 31))
        with self.assertRaises(AttributeError):
            facts.rows[0].watts = 10

    def test_reject_malformed_numeric_fields(self):
        for raw in (True, False, 1.0, float("nan"), float("inf"), -float("inf"), [], None, "", " ", "nan",
                    "Infinity", "1e2", "-1", "+1", "1,000", ".5", "1.", "１", "1.0000", "9"*50000, " "*32+"1"):
            with self.subTest(raw=str(raw)[:20]):
                with self.assertRaisesRegex(ValueError, "r hours"):
                    fixed("r", "A", 1, raw)
        for raw in ("1.0", 1.1, True):
            with self.assertRaisesRegex(ValueError, "r watts"):
                fixed("r", "A", raw, "0")
        self.assertEqual(fixed("r","A","0"*31+"1","0").watts,1)

    def test_integer_domain_and_limit_endpoints(self):
        for w in (1,100000):
            for h in (0,24):
                self.assertEqual(fixed("r","r",w,h).milli_hours,h*1000)
        for v in (0,100001,-1):
            with self.assertRaisesRegex(ValueError,"r watts"):
                fixed("r","A",v,1)
        for h in ("24.001",-1):
            with self.assertRaisesRegex(ValueError,"r hours"):
                fixed("r","A",1,h)
        for d in (0,32,True):
            with self.assertRaisesRegex(ValueError,"days"):
                scenario([],TARIFFS,1,days=d)
        for d in (1,31):
            self.assertEqual(scenario([],TARIFFS,1,days=d).days,d)
        for cap in (0,100001,False):
            with self.assertRaisesRegex(ValueError,"cap"):
                scenario([],TARIFFS,cap)
        for rate in (0,1000):
            self.assertEqual(scenario([],[(h,rate) for h in range(24)],1,rate).rates,(1000*rate,)*24)
        for bad in ("1000.001","0.0000",float("nan"),True):
            with self.assertRaisesRegex(ValueError,"tariff 23"):
                scenario([],TARIFFS[:-1]+((23,bad),),1)
            with self.assertRaisesRegex(ValueError,"flat rate"):
                scenario([],TARIFFS,1,bad)
        with self.assertRaisesRegex(ValueError,"milli_hours"):
            Row("r","r","other",1,0.0)
        with self.assertRaisesRegex(ValueError,"tariff 23"):
            Scenario((),(0,)*23+(True,),1)

    def test_tariff_pair_inventory(self):
        for pairs, field in ((TARIFFS[:-1],"23"), (TARIFFS[:-1]+(("22",3),),"22"),
                             (TARIFFS+((24,0),),"tariffs"), (TARIFFS[:-1]+((24,0),),"hour"),
                             (TARIFFS[:-1]+((False,0),),"hour"), (TARIFFS[:-1]+((0,),),"tariff")):
            with self.assertRaisesRegex(ValueError, field):
                scenario([],pairs,1)
        self.assertEqual(scenario([], [(h,str(h)) for h in reversed(range(24))],1).rates,
                         tuple(1000*h for h in range(24)))

    def test_row_count_names_ids_categories(self):
        rows = [flexible(str(i),"same",1,1) for i in range(4)] + [
            fixed(str(i),"水"*80,1,1) for i in range(4,32)]
        facts = scenario(rows,TARIFFS,1)
        self.assertEqual(tuple(j.id for j in facts.jobs),("0","1","2","3"))
        self.assertEqual(facts.rows[-1].name,"水"*80)
        for invalid in (rows+[fixed("32","x",1,1)], rows[:4]+[flexible("4","x",1,1)], [rows[0],rows[0]]):
            with self.assertRaises(ValueError):
                scenario(invalid,TARIFFS,1)
        for name in (" ","a"*81,"ab\x00c","\tA",None):
            with self.assertRaisesRegex(ValueError,"name"):
                fixed("r",name,1,1)
        for bad in (None,True,1,""," x","a\nb"):
            with self.assertRaisesRegex(ValueError,"ID"):
                fixed(bad,"A",1,1)
        with self.assertRaisesRegex(ValueError,"category"):
            fixed("r","r",1,1,"AC")
        edited = replace(facts,rows=(replace(rows[0],name="new"),*rows[1:]))
        self.assertEqual(tuple(r.id for r in edited.rows),tuple(r.id for r in facts.rows))
        self.assertEqual(edited.rows[1],facts.rows[1])

    def test_window_expansion_precision_and_short_window(self):
        self.assertEqual(flexible("r","A",1,24).starts,(0,))
        self.assertEqual(flexible("r","A",1,2,20,24).starts,(20,21,22))
        self.assertEqual(flexible("r","A",1,2,20,24,starts=[22,"20",20]).starts,(20,22))
        self.assertEqual(flexible("r","A",1,2,starts=[22]).milli_hours,2000)
        self.assertEqual(flexible("r","A",1,2,hours="2.000").milli_hours,2000)
        for kwargs in (dict(starts=[23]),dict(starts=[-1]),dict(starts=["1.5"]),dict(starts=[False]),
                       dict(starts=[0]*25),dict(opening=20,closing=19),dict(opening=2,closing=2),
                       dict(opening=24),dict(closing=25),dict(opening=-1),dict(opening=4,starts=[2]),
                       dict(opening=1,closing=3,starts=[2]),dict(hours="1.999")):
            with self.assertRaisesRegex(ValueError,"r "):
                flexible("r","A",1,2,**kwargs)
        for d in (0,25,"1.0",True):
            with self.assertRaisesRegex(ValueError,"r duration"):
                flexible("r","A",1,d)
        job = flexible("r","A",1,2,23,24)
        self.assertEqual(job.starts,())
        self.assertEqual(optimize(Scenario((job,),(0,)*24,1)).status,"INFEASIBLE")

    def test_baseline_relation_failures_leave_jobs_solvable(self):
        facts, entries = reference()
        for relation, message in ((None,"absent"), ((),"absent"), ("","absent"), (entries[:1],"missing"),
                (entries+(("foreign",20),),"unknown"), (entries+(entries[0],),"duplicate"),
                ((("washer","bad"),*entries[1:]),"washer"), ((("washer",False),*entries[1:]),"washer"),
                ((("washer",15),*entries[1:]),"allowed"), ((("washer",24),*entries[1:]),"washer"),
                ((("washer",22),("dishwasher",22),("heater",22)),"exceeds cap"),
                ({"washer":18},"malformed"), ((("washer",),),"expected"), ((("washer",18),)*33,"oversized")):
            with self.subTest(message=message):
                baseline = evaluate_baseline(facts,relation)
                self.assertIsNone(baseline.schedule)
                self.assertIn(message," ".join(baseline.errors))
                self.assertEqual(optimize(facts).status,"OPTIMAL")
        valid = evaluate_baseline(facts,entries[::-1])
        self.assertFalse(valid.errors)
        self.assertEqual(valid.schedule.assignments,entries)
        long = Scenario((flexible("r","A",1,2),),(1,)*24,1)
        self.assertIsNone(evaluate_baseline(long,(("r",23),)).schedule)
