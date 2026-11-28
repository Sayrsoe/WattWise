from html import unescape
from pathlib import Path
import unittest
from streamlit.testing.v1 import AppTest

APP=str(Path(__file__).resolve().parents[1]/"app.py")


class Pages(unittest.TestCase):
    def setUp(self):
        self.a=AppTest.from_file(APP,default_timeout=15).run()
    def clean(self):
        self.assertFalse(self.a.exception,[e.message for e in self.a.exception])
    def widget(self,t,label):
        return next(x for x in getattr(self.a,t) if x.label==label)
    def nav(self,page):
        self.widget("radio","Workspace").set_value(page).run();self.clean()
    def click(self,label):
        self.widget("button",label).click().run();self.clean()

    def choose(self, group, label, value):
        self.widget(group, label).set_value(value).run()
        self.clean()

    def optimize(self):
        self.nav("Smart Planner")
        self.click("Optimize")

    def proof(self):
        return self.a.code[0].value

    def rendered(self):
        return unescape("\\n".join(w.value for group in ("markdown", "caption", "text")
                                  for w in getattr(self.a,group)))

    def test_four_pages_replay_and_invalidation(self):
        pages = ("Overview", "Appliances", "Smart Planner", "Settings")
        self.assertEqual(tuple(self.widget("radio","Workspace").options), pages)
        for page in pages:
            self.nav(page)
            self.assertIn(page,[t.value for t in self.a.title])
            labels = {w.label for group in ("button", "radio", "selectbox") for w in getattr(self.a,group)}
            self.assertFalse(labels & {"Evaluate algorithms", "Compare six methods", "Laboratory",
                                       "Consultation", "Search method", "Heuristic", "Scenario", "Load scenario"})
            self.assertEqual("Optimize" in labels, page == "Smart Planner")
            self.assertEqual("Reset sample" in labels, page == "Settings")
        self.optimize()
        self.click("Replay A* search")
        self.click("Next")
        self.assertEqual(self.a.session_state.frame,1)
        self.click("Previous")
        self.assertEqual(self.a.session_state.frame,0)
        self.nav("Settings")
        self.click("Edit rates and limits")
        self.assertTrue(self.widget("radio","Workspace").disabled)
        self.widget("text_input","Days").set_value("29")
        self.click("Save changes")
        self.assertIsNone(self.a.session_state.record)
        self.assertIsNone(self.a.session_state.solution)
        self.assertEqual(self.a.session_state.facts.days,29)

    def test_relevant_question_rule_firings_and_memory(self):
        self.assertIn("Why this recommendation?", [block.label for block in self.a.expander])
        self.choose("selectbox","Recommendation evidence","review timing")
        self.assertIn("timing is negotiable [unknown]", self.proof())
        self.choose("radio","Can this appliance's run time change in practice?","Yes")
        self.assertIn("review timing [supported]", self.proof())
        self.assertIn("K07", self.proof())
        self.assertIn("Known and derived facts", self.rendered())
        self.assertIn("Rule firings", self.rendered())
        self.assertIn("user", self.rendered())
        self.click("Clear consultation answers")
        self.assertIn("timing is negotiable [unknown]", self.proof())

    def test_internal_fixtures_and_visible_multi_hop(self):
        from src.astar_optimizer import optimize
        from src.studio import example
        for name,status,cost in (("Flat tariff","OPTIMAL",16800000),("Zero tariff","OPTIMAL",0),
                                 ("Infeasible","INFEASIBLE",None),("Multi-hop diagnosis","EMPTY",None)):
            run = optimize(example(name)[0])
            self.assertEqual(run.status,status)
            self.assertEqual(run.schedule.micro_thb if run.schedule else None,cost)
        self.nav("Appliances")
        self.click("Add appliance")
        self.widget("text_input","Name").set_value("Study AC")
        self.widget("selectbox","Category").select("air_conditioner")
        self.widget("text_input","Running power (W)").set_value("1200")
        self.widget("text_input","Hours per day").set_value("8")
        self.click("Save changes")
        self.nav("Overview")
        self.choose("selectbox","Appliance recommendations",self.a.session_state.facts.rows[-1].id)
        self.choose("selectbox","Recommendation evidence","review usage")
        for token in ("K01","K02","K04","Alternate support","review usage"):
            self.assertIn(token,self.rendered())
        for token in ("OR · rule alternatives","AND · required premises","calculator"):
            self.assertIn(token,self.proof())
