"""Assertions for the presentation of actual reasoning and search records."""

from html import unescape
from dataclasses import replace
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from xml.etree import ElementTree

from streamlit.testing.v1 import AppTest

from src.astar_optimizer import Limits, optimize
from src.models import reference, schedule_for
from src.search_lab import benchmark
from src.search_lab import experiment
from src.ui_presentation import thb, table_text, tree_svg


APP = Path(__file__).resolve().parents[1] / "app.py"


class Rendering(TestCase):
    def test_exact_thb_and_literal_user_text(self):
        self.assertEqual([thb(v) for v in (12_600_000, 1, 0, -1, None)],
                         ["12.60", "0.000001", "0.00", "−0.000001", None])
        text = table_text("<img src=x>|[click](url)\n*unsafe*")
        for token in ("<", "|", "[", "*", "\n"):
            self.assertNotIn(token, text)
        self.assertIn("&#60;img", text)

    def test_tree_distinguishes_actual_event_types_and_path(self):
        facts, _ = reference()
        trace = experiment(facts)
        svg = ElementTree.fromstring(tree_svg(trace.events, trace.path))
        labels = [node.text for node in svg.iter("{http://www.w3.org/2000/svg}text")]
        self.assertIn("22.22.23", labels)
        self.assertIn("returned path", labels)
        self.assertIn("rejected", labels)
        self.assertTrue(set(labels) & {"generated", "popped", "expanded"})


class VisibleAI(TestCase):
    def setUp(self):
        self.app = AppTest.from_file(str(APP), default_timeout=15).run()
        self.clean()

    def clean(self):
        self.assertFalse(self.app.exception, [err.message for err in self.app.exception])

    def widget(self, kind, label):
        return next(w for w in getattr(self.app, kind) if w.label == label)

    def choose(self, kind, label, value):
        self.widget(kind, label).set_value(value).run()
        self.clean()

    def click(self, label):
        self.widget("button", label).click().run()
        self.clean()

    def page(self, page):
        self.choose("radio", "Workspace", page)

    def text(self):
        return unescape("\\n".join(item.value for kind in ("text", "markdown", "caption", "subheader")
                                  for item in getattr(self.app, kind)))

    def test_recorded_heuristic_and_no_reexecution_during_playback(self):
        with patch("src.astar_optimizer.optimize", wraps=optimize) as production, patch(
            "src.studio.experiment", wraps=experiment
        ) as replay:
            self.page("Smart Planner")
            production.assert_not_called()
            replay.assert_not_called()
            self.click("Optimize")
            production.assert_called_once()
            replay.assert_not_called()
            self.click("Replay A* search")
            root = self.app.session_state.record[1].events[0]
            for token in (f"H1 total · {thb(root.h)} THB", "Cheapest allowed run (THB)",
                          "Queue priority (g + h)", "Event 1 /", "Generated (blue)",
                          "No conventional CLOSED set", "separately instrumented A*/H1",
                          "Replay verified", "500 events and 30 OPEN entries"):
                self.assertIn(token, self.text())
            self.click("Next")
            self.page("Overview")
            self.page("Smart Planner")
            self.assertEqual(self.app.session_state.frame, 1)
            self.assertEqual(replay.call_args.args[1:], ("A*", "H1"))
            replay.assert_called_once()
            production.assert_called_once()

    def test_internal_benchmark_real_costs_effort_and_missing_schedules(self):
        facts, _ = reference()
        runs = benchmark(facts)
        by_method = {run.method:run for run in runs}
        self.assertEqual(len(by_method),6)
        for name in ("A*","UCS","Enumeration"):
            self.assertEqual((by_method[name].status, by_method[name].schedule.micro_thb),("OPTIMAL",12600000))
        for name in ("BFS","DFS","GBFS"):
            self.assertEqual((by_method[name].status, by_method[name].schedule.micro_thb),("FEASIBLE",29400000))
            self.assertEqual(by_method[name].schedule.micro_thb-by_method["Enumeration"].schedule.micro_thb,16800000)
        self.assertEqual(by_method["Enumeration"].metrics.leaves,252)
        self.assertTrue(all(by_method[name].metrics.peak for name in by_method if name!="Enumeration"))
        self.assertTrue(all(run.elapsed_seconds>=0 for run in runs))
        self.assertTrue(all(run.status=="INFEASIBLE" and run.schedule is None
                            for run in benchmark(replace(facts,cap=500))))

    def test_mismatch_incomplete_and_stale_replay_never_explain_production(self):
        self.page("Smart Planner")
        self.click("Optimize")
        session = self.app.session_state
        facts, version = session.facts,session.version
        genuine = experiment(facts)
        alternate = schedule_for(facts,(22,23,22))
        self.assertEqual(alternate.micro_thb,genuine.result.schedule.micro_thb)
        self.assertNotEqual(alternate.assignments,genuine.result.schedule.assignments)
        variants = (replace(genuine,result=replace(genuine.result,schedule=alternate)),
                    replace(genuine,result=replace(genuine.result,schedule=replace(alternate,micro_thb=1))),
                    experiment(facts,_limits=Limits(pops=1)))
        for run in variants:
            with patch("src.studio.experiment",return_value=run):
                self.click("Replay A* search")
            self.assertIn("Replay did not verify",self.app.warning[0].value)
            self.assertNotIn("Recorded search tree",self.text())
            self.assertEqual(session.solution[1].schedule,genuine.result.schedule)
        session.record = (version-1,genuine)
        self.app.run()
        self.clean()
        self.assertNotIn("Recorded search tree",self.text())
        with patch("src.studio.experiment",return_value=genuine):
            self.click("Replay A* search")
        self.assertIn("Recorded search tree",self.text())
        self.click("Optimize")
        self.assertIsNone(session.record)

    def test_schedule_cards_and_timeline_keep_flexible_scope(self):
        self.page("Smart Planner")
        self.click("Optimize")
        values = {item.label: item.value for item in self.app.metric}
        self.assertEqual(values["Original flexible charge"], "25.40 THB")
        self.assertEqual(values["Optimized flexible charge"], "12.60 THB")
        self.assertIn("Flexible energy before / after: 4.2 / 4.2 kWh", self.text())
        self.assertIn("24-hour timeline", self.text())
        self.assertIn("Flexible jobs only", self.text())
