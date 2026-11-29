"""Session-local views for the expert system and educational search."""
from dataclasses import replace

import streamlit as st

from .knowledge import QUESTIONS, backward, forward, observations
from .models import fixed, reference
from .search_lab import cost_bounds, experiment
from .ui_presentation import node_id, proof_lines, table_text, thb, tree_svg


def table(rows, **_):
    if not rows:
        return
    columns=tuple(dict.fromkeys(k for row in rows for k in row))
    def line(items):
        return "| "+" | ".join(items)+" |"
    lines=[line(map(table_text,columns)),line(["---"]*len(columns))]
    lines.extend(line(table_text(r.get(k)) for k in columns) for r in rows)
    st.markdown("\n".join(lines))


def example(name):
    facts, entries=reference()
    if name=="Flat tariff":
        facts=replace(facts,rates=(4000,)*24)
    elif name=="Zero tariff":
        facts=replace(facts,rates=(0,)*24)
    elif name=="Infeasible":
        facts=replace(facts,cap=500)
    elif name=="Multi-hop diagnosis":
        facts=replace(facts,rows=(fixed("study-ac","Study AC",1200,8,"air_conditioner"),))
        entries=()
    return facts,entries


def persistent_choice(widget, label, options, key, *, default=None, **kwargs):
    """Keep the choice in session state when Streamlit cleans up a hidden widget."""
    state = st.session_state
    widget_key = f"studio-widget-{key}"
    saved = state.get(key)
    if saved not in options:
        saved = default if default in options else options[0]
    state[key] = saved
    if state.get(widget_key) != saved:
        state[widget_key] = saved

    def remember():
        state[key] = state[widget_key]

    return widget(label, options, key=widget_key, on_change=remember, **kwargs)


def facts_table(memory):
    table([{"Fact": key, "Value": "True" if value.value else "False",
            "Source": value.source, "Evidence": value.detail}
           for key, value in memory.items()])


RECOMMENDATIONS = {
    "review usage": "Review this appliance’s daily usage.",
    "review timing": "Check whether a lower-priced start fits your routine.",
    "review overlap": "Check this run against the flexible-load cap when choosing start times.",
    "discuss standby hours": "Consider shortening the standby period if it suits your routine.",
    "explain modeled shift": "Review the start time in your current plan.",
}


def proof_view(goal, base, row, *, question_scope):
    """Show the actual backward tree and just the questions it requests."""
    state = st.session_state
    proof = backward(goal, base)
    st.code("\\n".join(proof_lines(proof)), language=None, wrap_lines=True)
    st.caption("A proof needs one OR branch, with all its AND premises. A contradicted fact is known false. An unknown fact lacks evidence.")
    for question in proof.questions:
        ans = st.radio(QUESTIONS[question], ["Unknown", "Yes", "No"], horizontal=True,
                       key=f"question-{question_scope}-{state.version}-{row.id}-{question}")
        if ans != "Unknown":
            state.answers[(row.id, question)] = ans == "Yes"
            st.rerun()


def recommendations(facts, entries):
    state = st.session_state
    st.subheader("Recommendations")
    if not facts.rows:
        st.caption("Add an appliance in Appliances to see recommendations based on your inputs.")
        return

    options = []
    for row in facts.rows:
        base = observations(facts, entries, row, state.answers, state.solution, state.version)
        memory, firings = forward(base)
        supported = [goal for goal in RECOMMENDATIONS if goal in memory and memory[goal].value]
        pending = []
        for goal, premise in (("review timing", "timing is negotiable"),
                              ("discuss standby hours", "standby is optional")):
            if goal not in supported:
                without_answer = {key: value for key, value in base.items() if key != premise}
                if backward(goal, without_answer).questions:
                    pending.append(goal)
        if supported or pending:
            options.append((row, base, memory, firings, supported, pending))
    if not options:
        st.caption("The current appliance inputs do not support a recommendation.")
        return

    names = {row.id: f"{row.name} · {i}" for i,row in enumerate(facts.rows, 1)}
    choice = persistent_choice(st.selectbox, "Appliance recommendations",
                               [item[0].id for item in options], "recommendation-row",
                               format_func=names.get)
    row, base, memory, firings, supported, pending = next(item for item in options if item[0].id == choice)
    for goal in supported:
        evidence = next(firing for firing in firings if firing.conclusion == goal and firing.added)
        st.markdown(f"**{RECOMMENDATIONS[goal]}**")
        st.caption(f"{evidence.rule} · " + " and ".join(evidence.premises))
    if not supported:
        st.caption("The current facts do not support a recommendation for this appliance.")
    with st.expander("Why this recommendation?"):
        labels = {goal: RECOMMENDATIONS[goal] for goal in supported}
        labels.update({goal: "Check if run timing can change" if goal == "review timing"
                       else "Check if standby time can change" for goal in pending})
        goal = persistent_choice(st.selectbox, "Recommendation evidence", list(labels),
                                 "recommendation-goal", format_func=labels.get)
        proof_view(goal, base, row, question_scope="overview")
        st.markdown("**Rule firings**")
        table([{"Rule": firing.rule, "Premises": " AND ".join(firing.premises),
                "Conclusion": firing.conclusion, "Effect": "Derived" if firing.added else "Alternate support"}
               for firing in firings])
        st.markdown("**Known and derived facts**")
        facts_table(memory)
        st.caption("These rules use the entered appliance data and illustrative thresholds.")
        if any(key[0] == row.id for key in state.answers) and st.button("Clear consultation answers"):
            state.answers = {key: value for key,value in state.answers.items() if key[0] != row.id}
            for key in list(state):
                if key.startswith(f"question-overview-{state.version}-{row.id}-"):
                    del state[key]
            st.rerun()


def plan_evidence(facts, entries):
    if not facts.jobs:
        return
    state = st.session_state
    st.markdown("**Evidence for a modeled start change**")
    names = {row.id: f"{row.name} · {i}" for i,row in enumerate(facts.rows, 1)}
    selected = persistent_choice(st.selectbox, "Appliance plan evidence",
                                  [row.id for row in facts.jobs], "plan-evidence-row",
                                  format_func=names.get)
    row = next(row for row in facts.jobs if row.id == selected)
    base = observations(facts, entries, row, state.answers, state.solution, state.version)
    proof_view("explain modeled shift", base, row, question_scope="plan")


def trace_scores(facts, event):
    st.write(f"**Queue priority (g + h) = {thb(event.priority)} THB**")
    st.write(f"g = {thb(event.g)} THB · h = {thb(event.h)} THB · "
             f"f = {thb(event.g + event.h)} THB · depth = {len(event.prefix)}")
    with st.expander("H1 calculation", expanded=True):
        costs, _ = cost_bounds(facts)
        rows = [{"Remaining job": job.name, "Cheapest allowed run (THB)": thb(min(starts.values()))}
                for job, starts in zip(facts.jobs[len(event.prefix):], costs[len(event.prefix):])]
        if rows:
            table(rows)
        else:
            st.caption("Every flexible job has been assigned.")
        st.write(f"**H1 total · {thb(event.h)} THB**")


def plan_replay(facts, production):
    """Replay the committed A* problem only on explicit request."""
    s = st.session_state
    st.caption("A separately instrumented A*/H1 replay uses the same inputs. The production plan stays authoritative.")
    st.caption("Each node assigns a prefix of flexible jobs. H1 sums the cheapest allowed run for each remaining job, "
               "relaxing shared capacity. Each feasible completion pays at least that sum.")
    if production.status not in ("OPTIMAL", "INFEASIBLE"):
        st.caption("A replay is available after a completed search proves an optimum or infeasibility.")
        return
    if st.button("Replay A* search"):
        s.record = (s.version, experiment(facts, "A*", "H1"))
        s.frame = 0
    if not s.record or s.record[0] != s.version:
        return
    run = s.record[1]
    if run.result.status != production.status or run.result.schedule != production.schedule:
        reason = f" ({run.result.reason})" if run.result.reason else ""
        st.warning(f"Replay did not verify the production result · {run.result.status}{reason}. "
                   "The production result still applies.")
        return
    st.subheader(f"A* replay · {run.result.status}")
    st.caption("Replay verified against production status, exact charge and canonical starts when a schedule exists.")
    if not run.events:
        st.caption("This execution ended before it recorded a search node.")
        return
    n=len(run.events)
    def move(i):s.frame=max(0,min(i,n-1))
    a,b,c=st.columns(3)
    a.button("Previous",on_click=move,args=(s.frame-1,),disabled=s.frame==0)
    b.button("Next",on_click=move,args=(s.frame+1,),disabled=s.frame==n-1)
    c.button("Restart playback",on_click=move,args=(0,))
    e=run.events[s.frame]
    st.write(f"**Event {e.seq} / {n} · {e.kind.capitalize()}**")
    action = f"start next job at {e.prefix[-1]:02}:00" if e.prefix else "initial state"
    st.write(f"Node **{node_id(e.prefix)}** · "
             f"Parent **{node_id(e.parent) if e.parent is not None else '—'}** · Action {action}")
    st.subheader("Recorded search tree")
    st.image(tree_svg(run.events[:s.frame+1], run.path if s.frame==n-1 else ()), width="stretch")
    st.caption("Generated (blue) · Popped (violet) · Expanded (slate) · Capacity rejected (red) · Returned path (light green). "
               "Each node label is its unique start-hour prefix. Event numbers count actions on those nodes.")
    st.caption("Window shows the latest 10 touched nodes and their ancestors. The final playback frame also shows the returned path when available.")
    trace_scores(facts, e)
    if e.detail:st.write(e.detail)
    with st.expander("OPEN snapshots and search counts"):
        for label, snapshot in (("before", e.before), ("after", e.after)):
            st.text(f"OPEN {label}:" + ("" if snapshot else " empty"))
            table([{"Order": i, "Prefix": node_id(prefix),
                    "Priority (THB)": thb(value)}
                   for i, (prefix, value) in enumerate(snapshot, 1)])
        st.caption(f"OPEN size after event {e.size} · First 30 entries per snapshot · {e.pops} pops · {e.expanded} expansions")
    with st.expander("Explored prefixes and final path"):
        st.text("Recorded expansions so far: "+", ".join(node_id(v.prefix) for v in run.events[:s.frame+1] if v.kind=="expanded"))
        st.text("Returned path: "+" → ".join(map(node_id,run.path)) if run.path else "No returned path.")
        st.caption("Each prefix has one parent. No conventional CLOSED set is used.")
    st.caption("Recording limit · 500 events and 30 OPEN entries per snapshot.")
    if run.omitted:st.warning(f"Trace truncated after {n} events; {run.omitted} later events omitted. Solver status is for the full bounded run.")
