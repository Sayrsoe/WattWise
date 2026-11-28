"""Validated integer facts. Monetary rates are milli-THB/kWh; usage is milli-hours."""
from dataclasses import dataclass
import re
import unicodedata
from itertools import count
from uuid import uuid4


class SessionIds:
    """Keep one allocator per session generation; row edits retain their ID."""
    def __init__(self):
        self.generation = uuid4().hex
        self._counter = count(1)

    def new(self):
        return f"{self.generation}-{next(self._counter)}"


def bounded(value, low, high, field):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{field}: expected an integer from {low} to {high}")
    return value


def number(raw, low, high, field, *, milli=False):
    """Parse whole user units, scaling by 1000 for decimal fields only."""
    scale = 1000 if milli else 1
    if type(raw) is int:
        bounded(raw, 0, high, field)
        return bounded(raw * scale, low, high, field)
    if type(raw) is not str or len(raw) > 32:
        raise ValueError(f"{field}: expected at most 32 characters of numeric text")
    pattern = r"[0-9]+(?:\.[0-9]{1,3})?" if milli else r"[0-9]+"
    text = raw.strip()
    if not re.fullmatch(pattern, text):
        raise ValueError(f"{field}: invalid numeric format")
    whole, _, fraction = text.partition(".")
    value = int(whole) * scale + int(fraction.ljust(3, "0"))
    return bounded(value, low, high, field)


def sequence(value, limit, field):
    if type(value) not in (list, tuple) or len(value) > limit:
        raise ValueError(f"{field}: expected up to {limit} entries")
    return value


def label(value, field):
    if type(value) is not str or any(unicodedata.category(c) in ("Cc", "Cs") for c in value):
        raise ValueError(f"{field}: expected text without control characters")
    name = value.strip()
    if not 1 <= len(name) <= 80:
        raise ValueError(f"{field}: expected 1 to 80 trimmed characters")
    return name


@dataclass(frozen=True, slots=True)
class Row:
    id: str
    name: str
    category: str
    watts: int
    milli_hours: int
    duration: int | None = None
    starts: tuple = ()

    def __post_init__(self):
        if type(self.id) is not str or not self.id or self.id != self.id.strip() or label(self.id, "row ID") != self.id:
            raise ValueError("row ID: invalid identifier")
        prefix = self.id + " "
        object.__setattr__(self, "name", label(self.name, prefix + "name"))
        if self.category not in ("other", "air_conditioner", "standby"):
            raise ValueError(prefix + "category: unknown category")
        bounded(self.watts, 1, 100_000, prefix + "watts")
        bounded(self.milli_hours, 0, 24_000, prefix + "milli_hours")
        if type(self.starts) is not tuple:
            raise ValueError(prefix + "starts: expected an immutable tuple")
        sequence(self.starts, 24, prefix + "starts")
        if self.duration is None:
            if self.starts:
                raise ValueError(prefix + "starts: fixed row has no schedule")
            return
        bounded(self.duration, 1, 24, prefix + "duration")
        if self.milli_hours != self.duration * 1000:
            raise ValueError(prefix + "usage: conflicts with one run per day")
        for start in self.starts:
            bounded(start, 0, 24 - self.duration, prefix + "start")
        object.__setattr__(self, "starts", tuple(sorted(set(self.starts))))


def fixed(row_id, name, watts, hours, category="other"):
    return Row(row_id, name, category, number(watts, 1, 100_000, f"{row_id} watts"),
               number(hours, 0, 24_000, f"{row_id} hours", milli=True))


def flexible(row_id, name, watts, duration, opening=0, closing=24, *, starts=None, category="other", hours=None):
    d = number(duration, 1, 24, f"{row_id} duration")
    first = number(opening, 0, 23, f"{row_id} open")
    end = number(closing, first + 1, 24, f"{row_id} close")
    if starts is None:
        allowed = tuple(range(first, end - d + 1))
    else:
        allowed = tuple(number(s, first, end - d, f"{row_id} start")
                        for s in sequence(starts, 24, f"{row_id} starts"))
    usage = 1000 * d if hours is None else number(hours, 0, 24_000, f"{row_id} hours", milli=True)
    return Row(row_id, name, category, number(watts, 1, 100_000, f"{row_id} watts"), usage, d, allowed)


def validate_rows(rows):
    if type(rows) is not tuple or len(rows) > 32 or any(type(r) is not Row for r in rows):
        raise ValueError("rows: expected up to 32 immutable appliances")
    ids = set()
    for row in rows:
        if row.id in ids:
            raise ValueError(f"{row.id} ID: duplicate row")
        ids.add(row.id)
    if sum(row.duration is not None for row in rows) > 4:
        raise ValueError("rows: at most four flexible jobs")


@dataclass(frozen=True, slots=True)
class Scenario:
    rows: tuple
    rates: tuple
    cap: int
    flat_rate: int = 4000
    days: int = 30

    def __post_init__(self):
        validate_rows(self.rows)
        if type(self.rates) is not tuple or len(self.rates) != 24:
            raise ValueError("tariffs: expected hours 0 to 23")
        for hour, rate in enumerate(self.rates):
            bounded(rate, 0, 1_000_000, f"tariff {hour}")
        bounded(self.cap, 1, 100_000, "cap")
        bounded(self.flat_rate, 0, 1_000_000, "flat rate")
        bounded(self.days, 1, 31, "days")

    @property
    def jobs(self):
        return tuple(row for row in self.rows if row.duration is not None)


def scenario(rows, tariffs, cap, flat_rate=4, days=30):
    rates = {}
    for pair in sequence(tariffs, 24, "tariffs"):
        if type(pair) not in (list, tuple) or len(pair) != 2:
            raise ValueError("tariff: expected hour and rate")
        hour = number(pair[0], 0, 23, "tariff hour")
        if hour in rates:
            raise ValueError(f"tariff {hour}: duplicate hour")
        rates[hour] = number(pair[1], 0, 1_000_000, f"tariff {hour}", milli=True)
    missing = sorted(set(range(24)) - rates.keys())
    if missing:
        raise ValueError(f"tariff {missing[0]}: missing hour")
    return Scenario(tuple(sequence(rows, 32, "rows")), tuple(rates[i] for i in range(24)),
                    number(cap, 1, 100_000, "cap"), number(flat_rate, 0, 1_000_000, "flat rate", milli=True),
                    number(days, 1, 31, "days"))


@dataclass(frozen=True, slots=True)
class Schedule:
    assignments: tuple
    loads: tuple
    micro_thb: int

    @property
    def watt_hours(self):
        return sum(self.loads)


def schedule_for(facts, starts):
    jobs = facts.jobs
    if len(starts) != len(jobs):
        raise ValueError("schedule: incomplete job coverage")
    loads = [0] * 24
    pairs = []
    for job, start in zip(jobs, starts, strict=True):
        if type(start) is not int or start not in job.starts:
            raise ValueError(f"{job.id} start: outside allowed hours")
        pairs.append((job.id, start))
        for hour in range(start, start + job.duration):
            loads[hour] += job.watts
            if loads[hour] > facts.cap:
                raise ValueError(f"{job.id} baseline: flexible load exceeds cap at hour {hour}")
    return Schedule(tuple(pairs), tuple(loads), sum(w*r for w, r in zip(loads, facts.rates, strict=True)))


@dataclass(frozen=True, slots=True)
class Baseline:
    individual: tuple
    schedule: Schedule | None
    errors: tuple


def evaluate_baseline(facts, entries=None):
    jobs = {job.id: job for job in facts.jobs}
    valid, seen, errors = {}, set(), []
    if entries is None or entries == "" or entries == () or entries == []:
        return Baseline((), None, ("baseline absent",))
    if type(entries) not in (list, tuple) or len(entries) > 32:
        return Baseline((), None, ("baseline: malformed or oversized relation",))
    for entry in entries:
        if type(entry) not in (list, tuple) or len(entry) != 2:
            errors.append("baseline: expected an ID and start")
            continue
        key, raw = entry
        if type(key) is not str or key not in jobs:
            errors.append("baseline ID: unknown row")
            continue
        if key in seen:
            errors.append(f"{key} baseline: duplicate ID")
            valid.pop(key, None)
            continue
        seen.add(key)
        try:
            start = number(raw, 0, 23, f"{key} baseline start")
            if start not in jobs[key].starts:
                raise ValueError(f"{key} baseline: outside allowed starts")
            valid[key] = start
        except ValueError as error:
            errors.append(str(error))
    errors.extend(f"{key} baseline: missing start" for key in jobs if key not in seen)
    schedule = None
    if not errors:
        try:
            schedule = schedule_for(facts, tuple(valid[key] for key in jobs))
        except ValueError as error:
            errors.append(str(error))
    return Baseline(tuple(valid.items()), schedule, tuple(errors))


def reference():
    jobs = (flexible("washer", "Washing machine", 1000, 1, 17, 24),
            flexible("dishwasher", "Dishwasher", 1200, 1, 18, 24),
            flexible("heater", "Water heater", 2000, 1, 18, 24))
    facts = Scenario(jobs, (7000,)*20 + (5000,)*2 + (3000,)*2, 3000)
    return facts, (("washer", 18), ("dishwasher", 19), ("heater", 20))
