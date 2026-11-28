"""Regression checks for optimizer evidence, view continuity and the walkthrough."""

from dataclasses import replace
from pathlib import Path
import unittest

from streamlit.testing.v1 import AppTest

from src.astar_optimizer import Limits, optimize
from src.knowledge import backward, observations
from src.models import fixed, reference


APP = Path(__file__).resolve().parents[1] / "app.py"
GOAL = "explain modeled shift"
PREMISE = "optimal run verified"
TIMING = "timing is negotiable"


class OptimizerEvidence(unittest.TestCase):
    def test_unrun_exhausted_and_both_stale_results_remain_unknown(self):
        facts, entries = reference()
        impossible = replace(facts, cap=500)
        for model, result, expected, version in (
            (facts, None, None, 2),
            (facts, optimize(facts, _limits=Limits(pops=1)), "BUDGET_EXHAUSTED", 2),
            (facts, optimize(facts), "OPTIMAL", 1),
            (impossible, optimize(impossible), "INFEASIBLE", 1),
        ):
            with self.subTest(status=expected, version=version):
                if result is not None:
                    self.assertEqual(result.status, expected)
                current = observations(model, entries, model.jobs[0], {},
                                       (version, result) if result else None, 2)
                self.assertNotIn(PREMISE, current)
                self.assertNotIn("original start differs", current)
                self.assertEqual(backward(GOAL, current).status, "unknown")

    def test_infeasible_contradiction_preserves_tariff_facts_and_row_scope(self):
        facts, entries = reference()
        fixed_row = fixed("fixed", "Fan", 100, 2, "other")
        other_job = replace(facts.jobs[0], id="other")
        facts = replace(facts, rows=(*facts.rows, fixed_row), cap=500)
        result = optimize(facts)
        self.assertEqual((result.status, result.schedule), ("INFEASIBLE", None))
        for row in facts.jobs:
            memory = observations(facts, entries, row, {}, (2, result), 2)
            self.assertEqual((memory[PREMISE].value, memory[PREMISE].source), (False, "optimizer"))
            self.assertIn("INFEASIBLE", memory[PREMISE].detail)
            self.assertNotIn("original start differs", memory)
            proof = backward(GOAL, memory)
            self.assertEqual(proof.status, "unsupported")
            k11 = proof.children[0]
            self.assertEqual((k11.label, k11.status), ("K11", "unsupported"))
            shift, priced = k11.children
            self.assertEqual(priced, backward("priced time choice", observations(facts, entries, row, {})))
            k10 = shift.children[0]
            self.assertEqual((k10.label, k10.status), ("K10", "unsupported"))
            self.assertEqual(k10.children[0].status, "contradicted")
            self.assertIn("INFEASIBLE", k10.children[0].detail)
        for row in (fixed_row, other_job):
            self.assertNotIn(PREMISE, observations(facts, entries, row, {}, (2, result), 2))

    def test_optimal_reconstructs_and_requires_a_baseline_for_shift(self):
        facts, entries = reference()
        result = optimize(facts)
        self.assertEqual(result.status, "OPTIMAL")
        row = facts.jobs[0]
        memory = observations(facts, entries, row, {}, (2, result), 2)
        self.assertTrue(memory[PREMISE].value)
        self.assertEqual(memory[PREMISE].source, "optimizer")
        self.assertEqual(backward(GOAL, memory).status, "supported")
        memory = observations(facts, (), row, {}, (2, result), 2)
        self.assertTrue(memory[PREMISE].value)
        self.assertNotIn("original start differs", memory)
        self.assertEqual(backward(GOAL, memory).status, "unknown")
        bad = replace(result, schedule=replace(result.schedule, micro_thb=0))
        with self.assertRaisesRegex(ValueError, "failed reconstruction"):
            observations(facts, entries, row, {}, (2, bad), 2)


class CorrectionViews(unittest.TestCase):
    def setUp(self):
        self.app = AppTest.from_file(str(APP), default_timeout=15).run()
        self.clean()

    def clean(self):
        self.assertFalse(self.app.exception, [e.message for e in self.app.exception])

    def widget(self, kind, label):
        return next(w for w in getattr(self.app, kind) if w.label == label)

    def change(self, kind, label, value):
        self.widget(kind, label).set_value(value).run()
        self.clean()

    def click(self, label):
        self.widget("button", label).click().run()
        self.clean()

    def visit(self, page):
        self.change("radio", "Workspace", page)
        self.assertIn(page, [w.value for w in self.app.title])

    def plan(self):
        self.visit("Smart Planner")
        self.click("Optimize")

    def trace_at_frame_one(self):
        self.plan()
        self.click("Replay A* search")
        self.click("Next")
        self.assertEqual(self.app.session_state.frame, 1)
        return self.app.session_state.record

    def timing(self, row):
        self.visit("Overview")
        self.change("selectbox", "Appliance recommendations", row)
        self.change("selectbox", "Recommendation evidence", "review timing")

    def test_scheduler_provenance_in_visible_backward_proof(self):
        self.visit("Smart Planner")
        self.assertFalse(self.app.code)
        self.click("Optimize")
        facts = self.app.session_state.facts
        self.assertEqual(self.app.session_state.solution[1].status, "OPTIMAL")
        self.assertIn("explain modeled shift [supported]", self.app.code[0].value)
        exhausted = optimize(facts, _limits=Limits(pops=1))
        self.assertEqual(exhausted.status, "BUDGET_EXHAUSTED")
        self.app.session_state.solution = (self.app.session_state.version, exhausted)
        self.app.run()
        self.clean()
        self.assertIn("optimal run verified [unknown]", self.app.code[0].value)
        self.visit("Settings")
        self.click("Edit rates and limits")
        self.widget("text_input", "Flexible load cap (W)").set_value("500")
        self.app.checkbox[0].check()
        self.click("Save changes")
        self.plan()
        self.assertEqual(self.app.session_state.solution[1].status, "INFEASIBLE")
        proof = self.app.code[0].value
        for line in ("explain modeled shift [unsupported]", "K10 [unsupported]",
                     "optimal run verified [contradicted]", "optimizer", "INFEASIBLE",
                     "original start differs [unknown]", "priced time choice [supported]"):
            self.assertIn(line, proof)

    def test_replay_and_evidence_appliance_resume(self):
        record = self.trace_at_frame_one()
        version = self.app.session_state.version
        row = self.app.session_state.facts.jobs[1]
        self.change("selectbox", "Appliance plan evidence", row.id)
        for page in ("Appliances", "Overview", "Settings"):
            self.visit(page)
            self.visit("Smart Planner")
            self.assertEqual(self.app.session_state.version, version)
            self.assertEqual(self.app.session_state.record, record)
            self.assertEqual(self.app.session_state.frame, 1)
            self.assertEqual(self.widget("selectbox", "Appliance plan evidence").value,row.id)
            self.assertIn("A* replay · OPTIMAL", [w.value for w in self.app.subheader])
            self.assertTrue(any("OPEN before:" in w.value for w in self.app.text))
            self.assertTrue(any("2 / " in w.value for w in self.app.markdown))

    def test_consultation_resumes_with_duplicate_names(self):
        first, second = self.app.session_state.facts.rows[:2]
        self.visit("Appliances")
        self.change("selectbox", "Appliance to edit", second.id)
        self.click("Edit appliance")
        self.change("text_input", "Name", first.name)
        self.click("Save changes")
        self.assertEqual([r.name for r in self.app.session_state.facts.rows[:2]], [first.name, first.name])
        self.timing(second.id)
        self.change("radio", "Can this appliance's run time change in practice?", "No")
        proof = self.app.code[0].value
        self.assertIn("timing is negotiable [contradicted]", proof)
        self.visit("Smart Planner")
        self.visit("Overview")
        self.assertEqual(self.widget("selectbox", "Appliance recommendations").value, second.id)
        self.assertEqual(self.widget("selectbox", "Recommendation evidence").value, "review timing")
        self.assertEqual(self.app.code[0].value, proof)
        self.assertEqual(self.app.session_state.answers, {(second.id, TIMING): False})
        self.change("selectbox", "Appliance recommendations", first.id)
        self.assertIn("timing is negotiable [unknown]", self.app.code[0].value)
        other = AppTest.from_file(str(APP), default_timeout=15).run()
        self.assertFalse(other.exception)
        self.assertEqual(other.session_state.answers, {})
        self.assertIsNone(other.session_state.record)
        self.visit("Appliances")
        self.change("selectbox", "Appliance to edit", second.id)
        self.click("Delete appliance")
        self.click("Save changes")
        self.assertNotIn(second.id, [row.id for row in self.app.session_state.facts.rows])
        self.visit("Overview")
        self.assertEqual(self.widget("selectbox", "Appliance recommendations").value, first.id)
        self.visit("Settings")
        self.click("Reset sample")
        new_first_id = self.app.session_state.facts.rows[0].id
        self.assertNotEqual(first.id,new_first_id)
        self.visit("Overview")
        self.assertEqual(self.widget("selectbox", "Appliance recommendations").value, new_first_id)

    def test_invalid_and_cancel_preserve_state_real_edit_invalidates_it(self):
        self.trace_at_frame_one()
        self.timing(self.app.session_state.facts.jobs[0].id)
        self.change("radio", "Can this appliance's run time change in practice?", "No")
        self.visit("Settings")
        self.click("Preview estimate")
        keys = ("facts", "version", "record", "frame", "solution", "answers", "what_if")
        before = {k: self.app.session_state[k] for k in keys}
        self.assertTrue(all(before[k] for k in keys))
        self.click("Edit rates and limits")
        self.change("text_input", "Days", "invalid")
        self.click("Save changes")
        self.assertTrue(self.app.error)
        self.assertEqual({k: self.app.session_state[k] for k in keys}, before)
        self.click("Cancel")
        self.assertEqual({k: self.app.session_state[k] for k in keys}, before)
        self.click("Edit rates and limits")
        self.change("text_input", "Days", "29")
        self.click("Save changes")
        self.assertEqual(self.app.session_state.facts.days, 29)
        self.assertEqual(self.app.session_state.version, before["version"] + 1)
        for key in ("record", "solution", "what_if"):
            self.assertIsNone(self.app.session_state[key], key)
        self.assertEqual(self.app.session_state.answers, {})
        self.assertEqual(self.app.session_state.frame, 0)
        self.visit("Smart Planner")
        self.assertFalse(any(w.label in {"Next","Replay A* search"} for w in self.app.button))

    def test_walkthrough_uses_actual_product_labels(self):
        self.visit("Settings")
        self.click("Reset sample")
        self.click("Edit rates and limits")
        for label in ("Hour 00", "Flexible load cap (W)"):
            self.widget("text_input", label)
        self.click("Cancel")
        self.visit("Appliances")
        self.click("Edit appliance")
        self.widget("text_input", "Original start (optional)")
        self.click("Cancel")
        self.plan()
        self.assertEqual(self.app.session_state.solution[1].schedule.micro_thb, 12600000)
        self.click("Replay A* search")
        self.assertEqual(self.app.session_state.record[1].result.schedule.micro_thb, 12600000)
        walkthrough = (APP.parent / "docs/WALKTHROUGH.md").read_text(encoding="utf-8")
        labels = ("**Settings**","**Reset sample**","**Smart Planner**","**Optimize**",
                  "**How this plan was calculated**","**Replay A* search**")
        passage = walkthrough.split("## Scheduling and search", 1)[1]
        offsets = [passage.index(label) for label in labels]
        self.assertEqual(offsets, sorted(offsets))
        self.assertIn("**Edit appliance**", walkthrough)
