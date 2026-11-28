"""Illustrative advice based on modeled prices and usage."""
from dataclasses import dataclass

from .models import evaluate_baseline


@dataclass(frozen=True, slots=True)
class Advice:
    row_id: str
    rule_id: str
    fact: str
    reason: str
    recommendation: str


def evaluate_rules(facts, entries=None):
    individual = dict(evaluate_baseline(facts, entries).individual)
    records = []
    for row in facts.rows:
        def emit(rule, fact, reason, action):
            records.append(Advice(row.id, rule, fact, reason, action))

        if row.id in individual and row.watts <= facts.cap:
            def charge(start):
                return row.watts * sum(facts.rates[start:start+row.duration])
            original = individual[row.id]
            best = min(row.starts, key=charge)
            if charge(best) < charge(original):
                emit("R01", f"Hour {original}: {charge(original)} micro-THB; hour {best}: {charge(best)} micro-THB.",
                     "This allowed run costs less at the modeled rates before competition with other jobs.",
                     f"Consider hour {best} and check the combined schedule.")
        if row.watts >= 2000:
            emit("R02", f"{row.watts} W running power", "Running power meets the illustrative 2000 W threshold.",
                 "Review overlap with other flexible appliances.")
        if row.category == "air_conditioner" and row.milli_hours > 6000:
            emit("R03", f"Air conditioner, {row.milli_hours} milli-hours/day", "Modeled AC use exceeds six hours daily.",
                 "Review the daily runtime and temperature setting.")
        energy = row.watts * row.milli_hours
        if energy >= 2_000_000:
            emit("R04", f"{energy} millionths of a kWh/day", "Modeled energy reaches at least 2 kWh daily.",
                 "Review this appliance's contribution to the household estimate.")
        if row.category == "standby" and row.milli_hours >= 12_000:
            emit("R05", f"Standby, {row.milli_hours} milli-hours/day", "Modeled standby use reaches 12 hours daily.",
                 "Check whether the device needs to remain on standby for that long.")
    return tuple(records)
