"""Exercise the real dashboard entry point with Streamlit AppTest."""
from pathlib import Path
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest
from src.astar_optimizer import Result, HeapMetrics


class Dashboard(unittest.TestCase):
    def setUp(self):
        self.at = AppTest.from_file(str(Path(__file__).resolve().parents[1]/"app.py"), default_timeout=15).run()
        self.clean()

    def clean(self):
        self.assertFalse(list(self.at.exception), list(self.at.exception))

    def widget(self, group, label):
        return next(w for w in getattr(self.at, group) if w.label == label)

    def click(self, label):
        self.widget("button",label).click().run()
        self.clean()

    def nav(self, page):
        self.widget("radio", "Workspace").set_value(page).run()
        self.clean()

    def fill(self, label, text):
        self.widget("text_input",label).set_value(text)

    def confirm(self):
        self.at.checkbox[0].check()

    def test_reference_optimization(self):
        self.assertIsNone(self.at.session_state.solution)
        self.nav("Smart Planner")
        self.click("Optimize")
        self.assertIn("12.60 THB",[m.value for m in self.at.metric])
        self.assertFalse(any(w.label == "Evaluate algorithms" for w in self.at.button))
        self.assertIn("50.4%"," ".join(m.value for m in self.at.markdown))

    def test_draft_invalid_cancel_and_commit(self):
        self.nav("Smart Planner")
        self.click("Optimize")
        self.nav("Settings")
        self.click("Edit rates and limits")
        self.assertTrue(self.widget("radio","Workspace").disabled)
        self.assertFalse(any(w.label == "Optimize" for w in self.at.button))
        self.assertNotIn("12.60 THB",[m.value for m in self.at.metric])
        self.fill("Days","1e2")
        self.click("Save changes")
        self.assertTrue(self.at.error)
        self.assertEqual(self.at.session_state.facts.days,30)
        self.click("Cancel")
        self.nav("Smart Planner")
        self.assertIn("12.60 THB",[m.value for m in self.at.metric])
        self.nav("Settings")
        self.click("Edit rates and limits")
        for label,v in [("Days","31"),("Flexible load cap (W)","3100"),("Household flat rate (THB/kWh)","5.125"),("Hour 23","2")]:
            self.fill(label,v)
        self.click("Save changes")
        f=self.at.session_state.facts
        self.assertEqual((f.days,f.cap,f.flat_rate,f.rates[23]),(31,3100,5125,2000))
        self.assertIsNone(self.at.session_state.solution)
        self.assertIsNone(self.at.session_state.record)

    def test_duplicate_name_crud_and_reset(self):
        old=self.at.session_state.facts.rows
        self.nav("Appliances")
        self.click("Add appliance")
        self.fill("Name",old[0].name)
        self.click("Save changes")
        added=self.at.session_state.facts.rows[-1]
        self.at.selectbox[0].select(added.id).run()
        self.click("Edit appliance")
        self.fill("Running power (W)","42")
        self.click("Save changes")
        self.assertEqual(self.at.session_state.facts.rows[:-1],old)
        self.assertEqual(self.at.session_state.facts.rows[-1].watts,42)
        self.click("Delete appliance")
        self.click("Save changes")
        self.assertEqual(self.at.session_state.facts.rows,old)
        self.nav("Settings")
        self.click("Reset sample")
        self.assertTrue(set(r.id for r in old).isdisjoint(r.id for r in self.at.session_state.facts.rows))

    def test_unavailable_baseline_requires_confirmation(self):
        self.nav("Appliances")
        self.click("Edit appliance")
        self.fill("Original start (optional)","wrong")
        self.click("Save changes")
        self.assertTrue(self.at.error)
        self.confirm()
        self.click("Save changes")
        self.nav("Smart Planner")
        self.click("Optimize")
        self.assertTrue(self.at.warning)
        self.assertIn("12.60 THB",[m.value for m in self.at.metric])

    def test_zero_rates(self):
        self.nav("Settings")
        self.click("Edit rates and limits")
        for i in range(24):
            self.fill(f"Hour {i:02d}","0")
        self.click("Save changes")
        self.nav("Smart Planner")
        self.click("Optimize")
        self.assertIn("N/A"," ".join(m.value for m in self.at.markdown))

    def test_empty_and_infeasible(self):
        self.nav("Settings")
        self.click("Edit rates and limits")
        self.fill("Flexible load cap (W)","500")
        self.confirm()
        self.click("Save changes")
        self.nav("Smart Planner")
        self.click("Optimize")
        self.assertEqual(self.at.session_state.solution[1].status,"INFEASIBLE")
        self.nav("Appliances")
        for _ in range(3):
            self.click("Delete appliance")
            self.confirm()
            self.click("Save changes")
        self.nav("Smart Planner")
        self.click("Optimize")
        self.assertEqual(self.at.session_state.solution[1].status,"EMPTY")
        self.nav("Overview")
        self.assertIn("0 kWh",[m.value for m in self.at.metric])

    def test_budget_exhaustion_view(self):
        result=Result("A*","BUDGET_EXHAUSTED","frontier",None,HeapMetrics(),0)
        with patch("src.astar_optimizer.optimize",return_value=result):
            self.nav("Smart Planner")
            self.click("Optimize")
        self.assertIn("BUDGET_EXHAUSTED",[h.value for h in self.at.subheader])
        self.assertNotIn("12.60 THB",[m.value for m in self.at.metric])

    def draft_hours(self):
        return [self.widget("text_input", f"Hour {hour:02d}").value for hour in range(24)]

    def apply_scheduler_rate(self, text):
        self.fill("Flat scheduler rate (THB/kWh)", text)
        self.click("Apply rate to all 24 hours")

    def test_scheduler_preset_cancel_validation_and_manual_override(self):
        self.nav("Smart Planner")
        self.click("Optimize")
        state = self.at.session_state
        self.click("Replay A* search")
        original = (state.version, state.facts, state.solution, state.record)
        self.nav("Settings")
        self.click("Edit rates and limits")
        before = self.draft_hours()
        for invalid in ("-1", "4.0001"):
            self.apply_scheduler_rate(invalid)
            self.assertTrue(self.at.error)
            self.assertEqual(self.draft_hours(), before)
        self.apply_scheduler_rate("4")
        self.assertEqual(self.draft_hours(), ["4"] * 24)
        self.assertTrue(self.widget("radio", "Workspace").disabled)
        self.assertFalse(any(w.label == "Optimize" for w in self.at.button))
        self.assertEqual((state.version, state.facts, state.solution, state.record), original)
        self.click("Cancel")
        self.assertEqual((state.version, state.facts, state.solution, state.record), original)
        self.nav("Smart Planner")
        self.assertIn("12.60 THB", [m.value for m in self.at.metric])
        self.assertIsNotNone(state.record)
        self.nav("Settings")
        self.click("Edit rates and limits")
        self.fill("Household flat rate (THB/kWh)", "5.125")
        self.apply_scheduler_rate("2.125")
        self.assertEqual(self.draft_hours(), ["2.125"] * 24)
        self.assertEqual(self.widget("text_input","Household flat rate (THB/kWh)").value, "5.125")
        self.fill("Hour 23", "3.001")
        self.click("Save changes")
        self.assertEqual(state.facts.rates, (2125,) * 23 + (3001,))
        self.assertEqual(state.facts.flat_rate, 5125)
        self.assertEqual(state.version, original[0]+1)
        self.assertIsNone(state.solution)
        self.assertIsNone(state.record)

    def test_scheduler_preset_positive_and_zero_comparisons(self):
        for rate, charge, percent in (("4","16.80","0.0%"), ("0","0.00","N/A")):
            with self.subTest(rate=rate):
                self.nav("Settings")
                self.click("Edit rates and limits")
                self.fill("Household flat rate (THB/kWh)", "5")
                self.apply_scheduler_rate(rate)
                self.assertEqual(self.draft_hours(), [rate] * 24)
                self.click("Save changes")
                self.assertEqual(self.at.session_state.facts.rates, (1000*int(rate),)*24)
                self.assertEqual(self.at.session_state.facts.flat_rate, 5000)
                self.nav("Smart Planner")
                self.click("Optimize")
                self.assertIn(charge + " THB", [m.value for m in self.at.metric])
                text = [m.value for m in self.at.markdown]
                self.assertIn(f"Original {charge} THB · Reduction 0.00 THB · {percent}", text)
                self.assertIn("Flexible energy before / after: 4.2 / 4.2 kWh", text)
                self.nav("Overview")
                self.assertIn("21.00 THB", [m.value for m in self.at.metric])

    def test_reset_nonfirst_then_edit_delete_settings_and_empty(self):
        state = self.at.session_state
        old = state.facts.rows
        self.nav("Appliances")
        self.at.selectbox[0].select(old[1].id).run()
        self.nav("Smart Planner")
        self.click("Optimize")
        self.nav("Settings")
        self.click("Reset sample")
        self.nav("Appliances")
        current = state.facts.rows
        self.assertTrue(set(r.id for r in old).isdisjoint(r.id for r in current))
        self.assertIn(self.at.selectbox[0].value, [r.id for r in current])
        self.assertIsNone(state.solution)
        self.assertIsNone(state.record)
        self.click("Edit appliance")
        self.assertEqual(self.widget("text_input","Name").value, current[0].name)
        self.click("Cancel")
        self.at.selectbox[0].select(current[1].id).run()
        self.click("Edit appliance")
        self.fill("Running power (W)", "900")
        self.click("Save changes")
        self.assertEqual(state.facts.rows[1].id, current[1].id)
        self.assertEqual(state.facts.rows[1].watts, 900)
        self.assertEqual(self.at.selectbox[0].value, current[1].id)
        self.click("Delete appliance")
        self.click("Save changes")
        self.assertEqual(state.facts.rows, (current[0], current[2]))
        self.nav("Settings")
        self.click("Edit rates and limits")
        self.assertEqual(len(self.draft_hours()), 24)
        self.click("Cancel")
        self.nav("Appliances")
        for _ in range(2):
            self.click("Delete appliance")
            self.click("Save changes")
        self.assertFalse(state.facts.rows)
        self.assertTrue(self.widget("button","Edit appliance").disabled)
        self.assertTrue(self.widget("button","Delete appliance").disabled)
        self.nav("Settings")
        self.click("Edit rates and limits")
        self.click("Cancel")

    def test_reset_keeps_second_session_independent(self):
        peer = AppTest.from_file(str(Path(__file__).resolve().parents[1]/"app.py"), default_timeout=15).run()
        next(w for w in peer.radio if w.label == "Workspace").set_value("Appliances").run()
        peer.selectbox[0].select(peer.session_state.facts.rows[1].id).run()
        next(w for w in peer.radio if w.label == "Workspace").set_value("Smart Planner").run()
        next(b for b in peer.button if b.label=="Optimize").click().run()
        peer_facts, peer_version = peer.session_state.facts, peer.session_state.version
        self.nav("Settings")
        self.click("Reset sample")
        self.nav("Settings")
        self.click("Edit rates and limits")
        self.apply_scheduler_rate("0")
        self.click("Save changes")
        peer.run()
        self.assertFalse(list(peer.exception))
        self.assertEqual((peer.session_state.facts, peer.session_state.version), (peer_facts, peer_version))
        self.assertIn("12.60 THB", [m.value for m in peer.metric])
        next(w for w in peer.radio if w.label == "Workspace").set_value("Appliances").run()
        self.assertEqual(peer.selectbox[0].value, peer_facts.rows[1].id)
