"""Version 1, canonical JSONL. Random draws run in ordered sequences only."""
import json
import random

from src.models import Row, Scenario

SEED = 4722026
FAMILIES = ("feasible_witness", "forced_overload", "flat_zero_ties", "duration_boundary", "mixed_constrained")


def dataset():
    rng = random.Random(SEED)
    for family in FAMILIES:
        for index in range(100):
            count = rng.randint(1 if family in ("feasible_witness", "flat_zero_ties") else 2, 4)
            watts = [250*rng.randint(1, 8) for _ in range(count)]
            durations = [rng.randint(1, 3) for _ in watts]
            rates = [rng.randint(0, 8000) for _ in range(24)]
            offset = rng.randint(0, 24-sum(durations))
            witness = [offset+sum(durations[:i]) for i in range(count)]
            starts = []
            for d, s in zip(durations, witness):
                others = [h for h in range(25-d) if h != s]
                starts.append(sorted([s] + rng.sample(others, rng.randint(0, 4))))
            cap = max(watts) + rng.choice((0, 250, 500))
            if family == "forced_overload":
                h = rng.randint(0, 24-max(durations[:2]))
                starts[:2] = [[h], [h]]
                cap = max(watts[:2])
                watts = [min(w, cap) for w in watts]
                witness = None
            elif family == "flat_zero_ties":
                rates = [rng.randint(1, 8000) if index % 2 == 0 else 0]*24
                starts[0] = sorted({witness[0], (witness[0]+1) % (25-durations[0])})
                cap = sum(watts)
            elif family == "duration_boundary":
                durations[0] = rng.randint(2, 3)
                h = 24 - durations[0]
                durations[1] = 1
                starts[:2] = [[h], [h-1, h]]
                cap = watts[0] + watts[1]
                for i in range(2, count):
                    watts[i] = min(watts[i], cap)
                    starts[i] = [sum(durations[2:i])]
                witness = [h, h] + [v[0] for v in starts[2:]]
            elif family == "mixed_constrained":
                h = rng.randint(8, 16)
                rates = [rng.randint(100, 8000) for _ in range(24)]
                rates[h:h+2] = [0, 1]
                durations[:2] = [1, 1]
                cap = max(watts)
                if index % 2:
                    cap = max(watts[:2])
                    watts = [min(w, cap) for w in watts]
                    starts[:2] = [[h], [h]]
                    witness = None
                else:
                    starts[:2] = [[0, h], [4, h]]
                    witness = [0, 4]
                for i in range(2, count):
                    starts[i] = sorted({18+3*(i-2), h})
                    if witness is not None:
                        witness.append(18+3*(i-2))
            yield dict(version=1, family=family, index=index, cap=cap, rates=rates, witness=witness,
                       jobs=[dict(id=f"j{i+1}", watts=w, duration=d, starts=s)
                             for i, (w, d, s) in enumerate(zip(watts, durations, starts, strict=True))])


def case_bytes(case):
    return (json.dumps(case, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def facts_for(case):
    return Scenario(tuple(Row(j["id"], "Appliance", "other", j["watts"], j["duration"]*1000,
                              j["duration"], tuple(j["starts"])) for j in case["jobs"]),
                    tuple(case["rates"]), case["cap"])


def measured(case, pairs):
    """Independent event-difference reconstruction on serialized facts, including ID coverage."""
    mapping = dict(pairs)
    jobs = case["jobs"]
    if len(mapping) != len(pairs) or tuple(mapping) != tuple(j["id"] for j in jobs):
        raise ValueError("Incomplete, unordered or duplicate IDs")
    changes = [0]*25
    charge = 0
    for job in jobs:
        s = mapping[job["id"]]
        end = s+job["duration"]
        if type(s) is not int or s not in job["starts"] or not 0 <= s < end <= 24:
            raise ValueError("Invalid returned start")
        changes[s] += job["watts"]
        changes[end] -= job["watts"]
        charge += job["watts"] * sum(case["rates"][s:end])
    load = 0
    loads = []
    for change in changes[:24]:
        load += change
        if load > case["cap"]:
            raise ValueError("Returned result exceeds capacity")
        loads.append(load)
    return tuple(loads), charge
