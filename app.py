"""WattWise energy management workspaces."""
from dataclasses import replace
from pathlib import Path

import streamlit as st

from src import astar_optimizer
from src.calculator import calculate, compare, decimal_text
from src.models import SessionIds, evaluate_baseline, fixed, flexible, number, scenario
from src.studio import example, plan_evidence, plan_replay, recommendations, table
from src.scenarios import invented, preview, restrict_hours, timeline
from src.ui_presentation import themed_timeline

st.set_page_config(page_title="WattWise · Energy management", layout="wide")
st.html(Path(__file__).resolve().with_name(".streamlit") / "wattwise.css")
s = st.session_state


def units(value, scale=1000, places=3):
    return decimal_text(value, scale, places).rstrip("0").rstrip(".") or "0"


def money(value):
    return decimal_text(value, 1_000_000, 2)


def commit(facts, baseline, windows):
    s.facts, s.baseline, s.windows = facts, baseline, windows
    row_ids = [row.id for row in facts.rows]
    if s.get("selection") not in row_ids:
        s.selection = row_ids[0] if row_ids else None
    s.record = None
    s.what_if = None
    s.answers = {}
    s.frame = 0
    s.version = s.get("version", 0) + 1
    s.editor, s.solution = None, None


def load_example(name):
    s.ids = SessionIds()
    s.quiet = None
    facts, starts = invented(name) if name in HOUSEHOLDS else example(name)
    original = dict(starts)
    rows = tuple(replace(r, id=s.ids.new()) for r in facts.rows)
    baseline = {new.id:original[old.id] for old,new in zip(facts.rows,rows) if old.id in original}
    commit(replace(facts, rows=rows), baseline,
           {r.id: (r.starts[0], r.starts[-1]+r.duration) for r in rows if r.starts})


def reset():
    load_example("Reference")


def edit(kind, key=None):
    if kind in ("edit", "delete") and key not in {row.id for row in s.facts.rows}:
        return
    s.editor = (kind, key)
    s.generation = s.get("generation", 0) + 1


HOUSEHOLDS = ("Student apartment", "Family household", "Constrained evening")
if "facts" not in s:
    reset()
f = s.facts
if s.editor and s.editor[0] in ("edit", "delete") and not any(r.id == s.editor[1] for r in f.rows):
    s.editor = None
entries = list(s.baseline.items())


def household():
    st.header("Household estimate")
    st.caption(f"All appliances · Flat rate {units(f.flat_rate)} THB/kWh · {f.days}-day billing period")
    _, total = calculate(f)
    if s.editor:
        st.caption("Showing the last committed household estimate while editing.")
    for col, label, value in zip(st.columns(4),
            ["Daily energy", f"Energy · {f.days} days", "Daily flat charge", f"Flat charge · {f.days} days"],
            [units(total.daily_micro_kwh, 10**6, 6)+" kWh", units(total.monthly_micro_kwh, 10**6, 6)+" kWh",
             decimal_text(total.daily_nano_thb, 10**9, 2)+" THB", decimal_text(total.monthly_nano_thb, 10**9, 2)+" THB"]):
        col.metric(label, value, border=True)


def inventory(overview=False):
    st.subheader("Daily usage breakdown" if overview else "Appliance inventory")
    if not overview:
        st.caption("Fixed appliances use daily hours. Flexible appliances run once in their allowed start window.")
        if s.quiet:
            st.caption(f"Quiet hours · {s.quiet[0]:02}:00–{s.quiet[1]:02}:00 · Edit in Settings.")
    individual, _ = calculate(f)
    estimates = dict(individual)
    if f.rows:
        rows = []
        for row in sorted(f.rows, key=lambda item: (-item.watts*item.milli_hours, item.name)):
            record = {"Appliance": row.name, "Type": "Flexible" if row.duration else "Fixed",
                      "Power (W)": row.watts, "Hours/day": units(row.milli_hours),
                      "Daily kWh": units(estimates[row.id].daily_micro_kwh, 10**6, 6)}
            if not overview:
                record["Original start"] = s.baseline.get(row.id)
                record["Permitted starts"] = (", ".join(f"{hour:02}:00" for hour in row.starts) or "None") if row.duration else None
                record["Duration (h)"] = row.duration
            rows.append(record)
        table(rows)
    else:
        st.info("Add an appliance to estimate household energy.")


def overview():
    with st.container(key="overview"):
        with st.container(key="overview-metrics"):
            household()
        with st.container(key="overview-details"):
            usage, advice = st.columns([3, 2], gap="medium")
            with usage, st.container(border=True, key="overview-usage"):
                inventory(overview=True)
            with advice, st.container(border=True, key="overview-recommendations"):
                recommendations(f, entries)


def management():
    names = {r.id: r.name for r in f.rows}
    row_ids = list(names)
    if s.get("selection") not in names:
        s.selection = row_ids[0] if row_ids else None
    selected = st.selectbox(
        "Appliance to edit", row_ids, index=row_ids.index(s.selection),
        format_func=lambda k: f"{names[k]} · {k.split('-')[-1]}",
        key=f"row-picker-{s.ids.generation}-{s.version}",
    ) if row_ids else None
    s.selection = selected
    for col, label, mode, key in zip(st.columns(3), ["Add appliance", "Edit appliance", "Delete appliance"],
                                     ["add","edit","delete"], [None,selected,selected]):
        col.button(label, on_click=edit, args=(mode,key), disabled=mode in ("edit","delete") and key is None)


def editor():
    mode, key = s.editor
    rows, starts, windows = list(f.rows), s.baseline.copy(), s.windows.copy()
    row = next((r for r in rows if r.id == key), None)
    st.subheader({"add":"Add appliance","edit":"Edit appliance","delete":"Delete appliance","settings":"Rates and limits"}[mode])
    def field(label, value):
        widget_key = f"d{s.generation}-{label}"
        if widget_key not in s:
            s[widget_key] = str(value)
        return st.text_input(label, key=widget_key, max_chars=80 if label=="Name" else 32)
    cap, rate, days = str(f.cap), units(f.flat_rate), str(f.days)
    rates = [(i, units(v)) for i,v in enumerate(f.rates)]
    quiet = s.quiet
    if mode == "settings":
        st.markdown("**Household assumptions and flexible load cap**")
        cap = field("Flexible load cap (W)", cap)
        rate = field("Household flat rate (THB/kWh)", rate)
        days = field("Days", days)
        st.markdown("**Time-of-use rates**")
        st.caption("Hourly modeled tariff in THB/kWh. The sample extends its first rate through hours 0–16.")
        uniform = field("Flat scheduler rate (THB/kWh)", "4")
        if st.button("Apply rate to all 24 hours"):
            try:
                validated = number(uniform, 0, 1_000_000, "Flat scheduler rate", milli=True)
            except ValueError as exc:
                st.error(str(exc))
            else:
                for hour in range(24):
                    s[f"d{s.generation}-Hour {hour:02d}"] = units(validated)
        cols = st.columns(4)
        for i,v in rates:
            with cols[i % 4]:
                rates[i] = (i, field(f"Hour {i:02d}", v))
        with st.expander("Quiet hours"):
            st.caption("Exclude flexible runs occupying any quiet hour. An interval may cross midnight.")
            enabled = st.toggle("Use quiet hours", value=quiet is not None, key=f"quiet-{s.generation}")
            if enabled:
                first,last = quiet or (22,7)
                quiet = (field("Quiet hours start",first),field("Quiet hours end (exclusive)",last))
            else:
                quiet = None
    elif mode == "delete":
        st.text(f"Remove {row.name} from this scenario?")
    else:
        kind = st.radio("Appliance type", ["Fixed","Flexible"], index=int(bool(row and row.duration)))
        st.caption("Fixed use is entered in hours per day. Flexible runs use whole-hour duration and 24-hour clock windows.")
        name = field("Name", row.name if row else "")
        cats = ["other","air_conditioner","standby"]
        cat = st.selectbox("Category", cats, index=cats.index(row.category) if row else 0)
        watts = field("Running power (W)", row.watts if row else 1000)
        if kind == "Fixed":
            hours = field("Hours per day", units(row.milli_hours) if row else "1")
        else:
            duration = field("Run duration (whole hours)", row.duration if row and row.duration else 1)
            opening, closing = windows.get(key,(0,24))
            opening = field("Window opens at", opening)
            closing = field("Window ends at (exclusive)", closing)
            baseline = field("Original start (optional)", starts.get(key,""))
    permit = st.checkbox("Allow saving with an unavailable original schedule")
    if st.button("Save changes"):
        try:
            if mode == "delete":
                rows.remove(row)
                starts.pop(key,None)
                windows.pop(key,None)
            elif mode in ("add","edit"):
                key = key or s.ids.new()
                if kind == "Flexible":
                    updated = flexible(key,name,watts,duration,opening,closing,category=cat)
                    starts[key] = baseline
                    windows[key] = (opening,closing)
                else:
                    updated = fixed(key,name,watts,hours,cat)
                    starts.pop(key,None)
                    windows.pop(key,None)
                if row:
                    rows[rows.index(row)] = updated
                else:
                    rows.append(updated)
            proposed = scenario(rows,rates,cap,rate,days)
            if quiet:
                quiet = (number(quiet[0],0,23,"Quiet start"),number(quiet[1],0,24,"Quiet end"))
            proposed = restrict_hours(proposed,windows,quiet)
            assessment = evaluate_baseline(proposed,list(starts.items()))
            if proposed.jobs and assessment.errors and not permit:
                raise ValueError(" · ".join(assessment.errors) + ". Confirm the checkbox to save without comparison.")
            s.quiet = quiet
            commit(proposed,starts,windows)
            st.rerun()
        except ValueError as exc:
            st.error(str(exc))
    if st.button("Cancel"):
        s.editor = None
        st.rerun()


def planner():
    names = {r.id:r.name for r in f.rows}
    st.header("Flexible schedule")
    st.caption(f"Flexible load cap {f.cap:,} W · This model charges flexible runs at the rate for each occupied hour.")
    if st.button("Optimize", type="primary"):
        s.solution = (s.version, astar_optimizer.optimize(f))
        s.record = None
        s.frame = 0
    if not s.solution:
        st.caption("Optimize to find a minimum modeled charge for the committed flexible jobs.")
    if s.solution and s.solution[0] == s.version:
        result = s.solution[1]
        comparison = compare(f,entries,result)
        st.subheader(result.status)
        if result.schedule:
            plan = result.schedule
            original, optimized = st.columns(2)
            original.metric("Original flexible charge",
                            money(comparison.baseline.micro_thb)+" THB" if comparison else "Unavailable",
                            border=True)
            with optimized, st.container(key="planner-optimized"):
                st.metric("Optimized flexible charge", money(plan.micro_thb)+" THB", border=True)
            before = {}
            if comparison:
                before = dict(comparison.baseline.assignments)
                savings_key = "planner-savings" if comparison.difference_micro_thb > 0 else None
                with st.container(key=savings_key):
                    st.write(f"Original {money(comparison.baseline.micro_thb)} THB · Reduction {money(comparison.difference_micro_thb)} THB · "
                             + (comparison.percentage_text+"%" if comparison.percentage_text else "N/A"))
                st.write(f"Flexible energy before / after: {units(comparison.baseline.watt_hours)} / {units(plan.watt_hours)} kWh")
                if comparison.difference_micro_thb:
                    st.caption("Start times lower the modeled charge. Both plans use the same amount of energy.")
                else:
                    st.caption("Both plans use the same amount of energy and have the same modeled charge.")
                if comparison.percentage_text is None:
                    st.caption("The percentage is unavailable because the original charge is zero.")
            else:
                st.warning("Original charge and savings unavailable. "+" · ".join(evaluate_baseline(f,entries).errors))
            st.subheader("Scheduled starts")
            table([{"Appliance":names[k],"ID":k,"Original start":f"{before[k]:02}:00" if k in before else None,"Optimized start":f"{v:02}:00"} for k,v in plan.assignments],hide_index=True)
            with st.expander("Hourly flexible load"):
                st.caption(f"Flexible jobs only · Cap {f.cap:,} W")
                table([{"Hour":f"{i:02}:00","Rate (THB/kWh)":units(f.rates[i]),"Original load (W)":comparison.baseline.loads[i] if comparison else None,
                           "Optimized load (W)":v} for i,v in enumerate(plan.loads)],hide_index=True)
            st.subheader("24-hour timeline")
            st.caption("Flexible jobs and hourly load in watts. The hourly table provides the same load values.")
            st.image(themed_timeline(timeline(f,plan,comparison.baseline if comparison else None)), width="stretch")
        else:
            message = {
                "EMPTY": "No flexible appliances to schedule.",
                "INFEASIBLE": "The search proved that no complete schedule fits the current constraints.",
                "BUDGET_EXHAUSTED": "The search reached a limit before proving a result.",
            }.get(result.status, result.status)
            st.info(message + (f" Reason · {result.reason}" if result.reason else ""))
            if result.status == "INFEASIBLE":
                st.caption("Review permitted start times in Appliances and the flexible-load cap and quiet hours in Settings.")
            elif result.status == "EMPTY":
                st.caption("Set an appliance to Flexible in Appliances if it can be scheduled.")
        with st.expander("How this plan was calculated"):
            st.caption("A* considers the allowed starts and flexible-load cap. The search allows up to 10 seconds, "
                       "400,000 pops and 100,000 frontier entries.")
            plan_evidence(f, entries)
            plan_replay(f, result)


PAGES = ("Overview", "Appliances", "Smart Planner", "Settings")
with st.sidebar:
    st.title("WattWise")
    st.caption("Energy management")
    page = st.radio("Workspace", PAGES, key="navigation", disabled=bool(s.editor))
    st.divider()
    st.caption(f"{len(f.rows)} appliances · {len(f.jobs)} flexible jobs")
    st.caption(f"{f.cap:,} W flexible cap · {f.days}-day estimate")

st.title(page)
if s.editor:
    st.caption("Draft open · estimates use committed inputs. Save or cancel to navigate.")
    editor()
    household()
elif page == "Overview":
    overview()
elif page == "Appliances":
    inventory()
    with st.container(border=True):
        st.subheader("Manage appliances")
        management()
elif page == "Smart Planner":
    planner()
elif page == "Settings":
    st.subheader("Scenario settings")
    a,b,c=st.columns(3)
    a.metric("Flexible cap", f"{f.cap:,} W", border=True)
    b.metric("Household flat rate", units(f.flat_rate)+" THB/kWh", border=True)
    c.metric("Monthly estimate", f"{f.days} days", border=True)
    st.button("Edit rates and limits",on_click=edit,args=("settings",))
    st.divider()
    st.subheader("Sample household")
    st.caption("Reset replaces the current inputs with the editable sample and clears results.")
    st.button("Reset sample", on_click=reset)
    st.divider()
    st.subheader("What-if estimate")
    st.caption("Preview the household flat-rate estimate before applying it to the current scenario.")
    a,b=st.columns(2)
    rate_key, days_key = f"what-rate-{s.version}", f"what-days-{s.version}"
    if rate_key not in s or days_key not in s:
        s[rate_key], s[days_key] = s.what_if[:2] if s.what_if else (units(f.flat_rate), str(f.days))
    rate = a.text_input("What-if flat rate (THB/kWh)", key=rate_key, max_chars=32)
    days = b.text_input("What-if days", key=days_key, max_chars=32)
    if st.button("Preview estimate"):
        try:
            s.what_if=(rate,days,preview(f,rate,days))
        except ValueError as exc:
            s.what_if=None
            st.error(str(exc))
    if s.what_if and s.what_if[:2]==(rate,days):
        proposed,old,new=s.what_if[2]
        table([{"Estimate":label,"Monthly kWh":units(v.monthly_micro_kwh,10**6,6),
                "Monthly flat charge (THB)":decimal_text(v.monthly_nano_thb,10**9,2)}
               for label,v in (("Current",old),("What-if",new))])
        if st.button("Apply preview to household"):
            commit(proposed,s.baseline,s.windows)
            st.rerun()
