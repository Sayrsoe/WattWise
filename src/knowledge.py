"""A finite, appliance-scoped positive rule language in disjunctive normal form."""
from dataclasses import dataclass

from .models import schedule_for


@dataclass(frozen=True)
class Rule:
    id: str
    conclusion: str
    alternatives: tuple  # OR of clauses; every predicate in one clause is required.

    def expression(self):
        return " OR ".join("(" + " AND ".join(clause) + ")" for clause in self.alternatives)


RULES = (
    Rule("K01", "substantial use", (("daily energy ≥ 2 kWh",),)),
    Rule("K02", "long AC runtime", (("air conditioner", "usage > 6 h"),)),
    Rule("K03", "long standby", (("standby", "usage ≥ 12 h"),)),
    Rule("K04", "review usage", (("substantial use",), ("long AC runtime",), ("long standby",))),
    Rule("K05", "time choice", (("flexible job", "multiple starts"),)),
    Rule("K06", "priced time choice", (("time choice", "run costs vary"),)),
    Rule("K07", "review timing", (("priced time choice", "timing is negotiable"),)),
    Rule("K08", "review overlap", (("flexible job", "power ≥ 2000 W"),)),
    Rule("K09", "review operating plan", (("review usage", "review timing"), ("review overlap",))),
    Rule("K10", "modeled shift", (("optimal run verified", "original start differs"),)),
    Rule("K11", "explain modeled shift", (("modeled shift", "priced time choice"),)),
    Rule("K12", "discuss standby hours", (("long standby", "standby is optional"),)),
)
QUESTIONS = {"timing is negotiable": "Can this appliance's run time change in practice?",
             "standby is optional": "Can its standby period be shortened in this example?"}


@dataclass(frozen=True)
class Evidence:
    value: bool
    source: str
    detail: str


def observations(facts, entries, row, answers, solution=None, version=None):
    """One working memory per row ID. Only the active version can supply solver facts."""
    def input_fact(value, detail):
        return Evidence(value, "input", detail)

    use = row.milli_hours
    energy = row.watts * use
    memory = {
        "daily energy ≥ 2 kWh": Evidence(energy >= 2_000_000, "calculator", f"{energy}/1,000,000 kWh per day"),
        "air conditioner": input_fact(row.category == "air_conditioner", row.category),
        "standby": input_fact(row.category == "standby", row.category),
        "usage > 6 h": input_fact(use > 6000, f"{use} milli-hours/day"),
        "usage ≥ 12 h": input_fact(use >= 12000, f"{use} milli-hours/day"),
        "power ≥ 2000 W": input_fact(row.watts >= 2000, f"{row.watts} W"),
        "flexible job": input_fact(row.duration is not None, "One daily run" if row.duration else "Fixed use"),
        "multiple starts": input_fact(len(row.starts)>1, f"{len(row.starts)} permitted starts"),
    }
    costs = {row.watts * sum(facts.rates[h:h+row.duration]) for h in row.starts}
    memory["run costs vary"] = Evidence(len(costs)>1, "calculator", f"{len(costs)} distinct modeled run charges")
    for predicate in QUESTIONS:
        answer = answers.get((row.id, predicate))
        if type(answer) is bool:
            memory[predicate] = Evidence(answer, "user", QUESTIONS[predicate])
    if solution and version is not None and solution[0] == version and row in facts.jobs:
        result = solution[1]
        if result.status == "INFEASIBLE":
            memory["optimal run verified"] = Evidence(
                False, "optimizer", "INFEASIBLE: production search proved no complete schedule exists"
            )
        elif result.status=="OPTIMAL" and result.schedule:
            plan = result.schedule
            starts = tuple(h for _,h in plan.assignments)
            if plan != schedule_for(facts, starts):
                raise ValueError("Current optimizer schedule failed reconstruction")
            start = dict(plan.assignments)[row.id]
            memory["optimal run verified"] = Evidence(True,"optimizer",f"Verified start {start:02}:00")
            from .models import evaluate_baseline
            baseline = evaluate_baseline(facts, entries).schedule
            if baseline:
                old = dict(baseline.assignments)[row.id]
                memory["original start differs"] = Evidence(old!=start,"optimizer",f"Original {old:02}:00, optimized {start:02}:00")
    return memory


@dataclass(frozen=True)
class Firing:
    rule: str
    premises: tuple
    conclusion: str
    added: bool


def forward(base, rules=RULES):
    memory = dict(base)
    fired, trace = set(), []
    while True:
        changed = False
        for rule in rules:
            for clause in rule.alternatives:
                activation = (rule.id, clause)
                if activation in fired or not all(p in memory and memory[p].value for p in clause):
                    continue
                fired.add(activation)
                added = rule.conclusion not in memory
                if added:
                    memory[rule.conclusion] = Evidence(True, "derived", rule.id)
                    changed = True
                trace.append(Firing(rule.id, clause, rule.conclusion, added))
        if not changed:
            return memory, tuple(trace)


@dataclass(frozen=True)
class Proof:
    label: str
    status: str
    detail: str = ""
    children: tuple = ()
    questions: tuple = ()


def backward(goal, base, rules=RULES, path=()):
    """Branch-local cycle detection preserves alternate acyclic proofs."""
    if goal in base:
        fact = base[goal]
        return Proof(goal, "supported" if fact.value else "contradicted", f"{fact.source} · {fact.detail}")
    if goal in path:
        return Proof(goal, "unsupported", "Cycle on this proof branch")
    branches = []
    for rule in rules:
        if rule.conclusion != goal:
            continue
        for clause in rule.alternatives:
            children = tuple(backward(p,base,rules,path+(goal,)) for p in clause)
            statuses = {c.status for c in children}
            if statuses == {"supported"}:
                status = "supported"
            elif statuses & {"contradicted","unsupported"}:
                status = "unsupported"
            else:
                status = "unknown"
            missing = tuple(dict.fromkeys(q for c in children for q in c.questions)) if status=="unknown" else ()
            branches.append(Proof(rule.id,status," AND ".join(clause),children,missing))
    if not branches:
        return Proof(goal,"unknown","No observation available",questions=(goal,) if goal in QUESTIONS else ())
    statuses = {b.status for b in branches}
    status = "supported" if "supported" in statuses else "unknown" if "unknown" in statuses else "unsupported"
    missing = tuple(dict.fromkeys(q for b in branches for q in b.questions)) if status=="unknown" else ()
    return Proof(goal,status,"Alternative rule branches",tuple(branches),missing)
