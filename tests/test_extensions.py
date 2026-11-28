from dataclasses import replace
import unittest
from xml.etree import ElementTree

from src.astar_optimizer import optimize
from src.models import evaluate_baseline, flexible, reference
from src.scenarios import invented, preview, restrict_hours, timeline
from test_studio import Pages as _PageHarness


class Extras(unittest.TestCase):
    def test_wrap_quiet_hours_multihour_and_restore(self):
        facts,_=reference()
        row=flexible("job","Job",1000,2,0,24)
        facts=replace(facts,rows=(row,))
        windows={row.id:(0,24)}
        quiet=restrict_hours(facts,windows,(22,7))
        self.assertEqual(quiet.jobs[0].starts,tuple(range(7,21)))
        self.assertEqual(restrict_hours(quiet,windows,None),facts)
        self.assertEqual(optimize(restrict_hours(facts,windows,(0,24))).status,"INFEASIBLE")
        with self.assertRaises(ValueError):restrict_hours(facts,windows,(7,7))

    def test_preview_is_exact_and_pure(self):
        facts,_=reference()
        proposed,old,new=preview(facts,"5.125","31")
        self.assertEqual((facts.flat_rate,facts.days),(4000,30))
        self.assertEqual((proposed.flat_rate,proposed.days),(5125,31))
        self.assertEqual(new.monthly_nano_thb,4_200_000*5125*31)
        self.assertEqual(old.monthly_nano_thb,4_200_000*4000*30)
        with self.assertRaises(ValueError):preview(facts,"1e2",31)

    def test_timeline_geometry_and_escaping(self):
        facts,entries=reference()
        plan=optimize(facts).schedule
        baseline=evaluate_baseline(facts,entries).schedule
        facts=replace(facts,rows=(replace(facts.rows[0],name="<&>"),*facts.rows[1:]))
        doc=ElementTree.fromstring(timeline(facts,plan,baseline))
        bars=doc.findall("{*}rect")
        self.assertEqual(len([r for r in bars if r.get("fill")=="#55d5ba"]),27)
        self.assertTrue(any(r.get("x")==str(120+22*24) and r.get("width")=="24" for r in bars))
        self.assertIn("Original unavailable",timeline(facts,plan,None))

    def test_invented_scenarios(self):
        for name,count,status in (("Student apartment",2,"OPTIMAL"),("Family household",3,"OPTIMAL"),
                                  ("Constrained evening",2,"INFEASIBLE")):
            f,b=invented(name);self.assertEqual(len(f.rows),count);self.assertEqual(optimize(f).status,status)
            self.assertEqual(set(dict(b)),{r.id for r in f.jobs})


class ExtensionViews(unittest.TestCase):
    setUp=_PageHarness.setUp
    widget=_PageHarness.widget
    click=_PageHarness.click
    nav=_PageHarness.nav
    clean=_PageHarness.clean

    def test_preview_confirm_and_load_editable_sample(self):
        self.nav("Settings")
        initial=self.a.session_state.facts;version=self.a.session_state.version
        self.widget("text_input","What-if days").set_value("31")
        self.click("Preview estimate")
        self.assertEqual(self.a.session_state.facts,initial)
        self.assertEqual(self.a.session_state.version,version)
        self.click("Apply preview to household")
        self.assertEqual(self.a.session_state.facts.days,31)
        self.click("Reset sample")
        self.assertEqual(len(self.a.session_state.baseline),3)
        self.assertEqual(self.a.session_state.facts.days,30)
        self.nav("Smart Planner");self.click("Optimize")
        self.assertIn("24-hour timeline",[x.value for x in self.a.subheader])
        self.assertFalse(self.a.warning)
        self.nav("Appliances");self.click("Edit appliance")
        self.widget("text_input","Name").set_value("Bedroom fan");self.click("Save changes")
        self.assertEqual(self.a.session_state.facts.rows[0].name,"Bedroom fan")

    def test_quiet_hours_edit_cancel_and_restore(self):
        self.nav("Settings");self.click("Edit rates and limits")
        self.widget("toggle","Use quiet hours").set_value(True).run();self.clean()
        self.click("Cancel")
        self.assertIsNone(self.a.session_state.quiet)
        self.click("Edit rates and limits")
        self.widget("toggle","Use quiet hours").set_value(True).run()
        self.click("Save changes")
        self.assertEqual(self.a.session_state.quiet,(22,7))
        self.assertTrue(all(max(r.starts)<22 for r in self.a.session_state.facts.jobs))
        self.click("Edit rates and limits")
        self.widget("toggle","Use quiet hours").set_value(False).run()
        self.click("Save changes")
        self.assertIsNone(self.a.session_state.quiet)
        self.assertTrue(all(max(r.starts)==23 for r in self.a.session_state.facts.jobs))

# Avoid rediscovering the imported TestCase as part of this suite.
del _PageHarness
