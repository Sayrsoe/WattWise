"""Editable classroom scenarios and previews on the original calculation model."""
from dataclasses import replace
from html import escape

from .calculator import calculate
from .models import Scenario, fixed, flexible, number, reference


def invented(name):
    template,_=reference()
    if name=="Student apartment":
        rows=(fixed("fan","Desk fan",45,6),flexible("washer","Compact washer",650,1,16,24))
        return replace(template,rows=rows,cap=1500),(("washer",18),)
    if name=="Family household":
        rows=(fixed("ac","Living room AC",1200,8,"air_conditioner"),
              flexible("washer","Washer",1000,2,8,23),flexible("dryer","Dryer",1800,2,12,24))
        return replace(template,rows=rows,cap=2500),(("washer",16),("dryer",19))
    if name=="Constrained evening":
        rows=tuple(flexible(k,n,2000,2,20,23) for k,n in (("dryer","Dryer"),("heater","Water heater")))
        return replace(template,rows=rows,cap=3000),(("dryer",20),("heater",21))
    raise ValueError("Unknown household example")


def restrict_hours(facts,windows,quiet):
    """Expand the saved windows afresh so removing a preference restores legal starts."""
    if quiet is None:
        banned=set()
    else:
        start,end=quiet
        if type(start) is not int or type(end) is not int or not 0<=start<24 or not 0<=end<=24 or start==end:
            raise ValueError("Quiet hours need distinct start and end hours in the day.")
        banned=set(range(start,end)) if end>start else set(range(start,24))|set(range(end))
    rows=[]
    for row in facts.rows:
        if row.duration is None:
            rows.append(row)
            continue
        opening,closing=map(int,windows[row.id])
        starts=tuple(h for h in range(opening,closing-row.duration+1)
                     if banned.isdisjoint(range(h,h+row.duration)))
        rows.append(replace(row,starts=starts))
    return replace(facts,rows=tuple(rows))


def preview(facts,rate,days):
    proposed=replace(facts,flat_rate=number(rate,0,1_000_000,"What-if flat rate",milli=True),
                     days=number(days,1,31,"What-if days"))
    return proposed,calculate(facts)[1],calculate(proposed)[1]


def timeline(facts,plan,baseline):
    """Draw exact occupied intervals and a before/after bar pair for every hour."""
    left,unit=120,24
    bottom=60+len(facts.jobs)*42+95
    svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="736" height="{bottom+34}" viewBox="0 0 736 {bottom+34}">',
         '<rect width="100%" height="100%" fill="#102d31"/>']
    def text(x,y,value,size=11):
        svg.append(f'<text x="{x}" y="{y}" fill="#eff8f7" font-family="sans-serif" font-size="{size}">{escape(str(value))}</text>')
    def bar(x,y,w,h,color):
        svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{color}"/>')
    before=dict(baseline.assignments) if baseline else {}
    after=dict(plan.assignments)
    for h in range(24):
        text(left+h*unit,18,f"{h:02}")
    for i,job in enumerate(facts.jobs):
        y=32+i*42
        text(5,y+12,job.name[:16]);text(5,y+26,f"{job.watts} W")
        if baseline:bar(left+unit*before[job.id],y,unit*job.duration,8,"#96abd3")
        bar(left+unit*after[job.id],y+12,unit*job.duration,9,"#55d5ba")
    text(5,bottom-78,"Flexible load");text(5,bottom-65,f"Cap {facts.cap} W")
    bar(left,bottom-80,24*unit,1,"#f2c074")
    for h,load in enumerate(plan.loads):
        x=left+unit*h
        if baseline:
            height=80*baseline.loads[h]/facts.cap
            bar(x,bottom-height,8,height,"#96abd3")
        height=80*load/facts.cap
        bar(x+9,bottom-height,8,height,"#55d5ba")
    text(5,bottom+20,"Blue: original" if baseline else "Original unavailable")
    text(155,bottom+20,"Teal: optimized")
    text(315,bottom+20,"Amber: flexible power cap")
    return "".join(svg)+"</svg>"
