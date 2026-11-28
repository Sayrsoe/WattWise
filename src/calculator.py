"""Exact estimates for the modeled flat household rate and flexible-run comparison."""
from dataclasses import dataclass

from .models import Schedule, bounded, evaluate_baseline, schedule_for, sequence, validate_rows


def decimal_text(numerator, denominator, places):
    """Format a nonnegative ratio, rounding half up exactly once."""
    units, remainder = divmod(numerator * 10**places, denominator)
    units += 2 * remainder >= denominator
    whole, fraction = divmod(units, 10**places)
    return f"{whole}.{fraction:0{places}d}" if places else str(whole)


@dataclass(frozen=True, slots=True)
class Estimate:
    daily_micro_kwh: int
    monthly_micro_kwh: int
    daily_nano_thb: int
    monthly_nano_thb: int


def estimate_energy(rows, days=30, flat_rate=4000):
    """Estimate from validated rows and a normalized flat milli-THB/kWh rate."""
    rows = tuple(sequence(rows, 32, "rows"))
    validate_rows(rows)
    bounded(days, 1, 31, "days")
    bounded(flat_rate, 0, 1_000_000, "flat rate")

    def estimate(energy):
        charge = energy * flat_rate
        return Estimate(energy, energy * days, charge, charge * days)

    rows = tuple((r.id, estimate(r.watts * r.milli_hours)) for r in rows)
    return rows, estimate(sum(e.daily_micro_kwh for _, e in rows))


def calculate(facts):
    return estimate_energy(facts.rows, facts.days, facts.flat_rate)


@dataclass(frozen=True, slots=True)
class Comparison:
    baseline: Schedule
    optimized: Schedule
    difference_micro_thb: int
    percentage_text: str | None


def compare(facts, entries, result):
    original = evaluate_baseline(facts, entries).schedule
    if original is None:
        return None
    if result.status == "INFEASIBLE":
        raise RuntimeError("A valid baseline contradicts infeasibility")
    if result.status != "OPTIMAL":
        return None
    solution = result.schedule
    verified = schedule_for(facts, tuple(s for _, s in solution.assignments))
    if solution != verified or original.watt_hours != verified.watt_hours:
        raise RuntimeError("Returned schedule failed reconstruction")
    difference = original.micro_thb - verified.micro_thb
    if difference < 0:
        raise RuntimeError("Returned minimum is more expensive than the baseline")
    percent = decimal_text(100*difference, original.micro_thb, 1) if original.micro_thb else None
    return Comparison(original, verified, difference, percent)
