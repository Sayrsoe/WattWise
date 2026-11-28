# WattWise 2.1 walkthrough

## Four workspaces

**Overview** estimates household energy and charge from the committed usage and flat rate. The daily breakdown shows which appliances contribute to the estimate. **Appliances** manages fixed usage, flexible duration, permitted starts, and the optional original start by stable appliance ID. Use **Edit appliance** to update a row. **Settings** holds the separate flat estimate rate and the 24 hourly scheduling rates. **Smart Planner** schedules flexible jobs.

The draft editor preserves the committed scenario until Save. Cancel leaves the prior plan intact. A successful edit, reset or confirmed what-if clears the plan, replay, preview and scoped answers. Each browser session has its own inputs. Quiet hours in **Edit rates and limits** restrict every occupied hour and may cross midnight.

## Scheduling and search

In **Settings**, use **Reset sample** to start with the editable reference household. In **Smart Planner**, press **Optimize**. The unchanged production A* minimizes the flexible-job charge subject to allowed start times and the flexible load cap. The sample is 25.40 THB originally and 12.60 THB optimized. Both schedules use 4.2 kWh. Read the **24-hour timeline** and **Hourly flexible load** to see the result that meets the cap. At 4 THB/kWh in every hour the sample costs 16.80 THB both ways. At zero, the percentage is unavailable. An invalid or missing original schedule leaves the original cost unavailable while a legal optimized schedule can still be shown.

Open **How this plan was calculated** and press **Replay A* search**. This separately instrumented A*/H1 run uses the committed scenario. The application checks its completion status, exact cost and canonical schedule against production before showing its explanation. A mismatching or incomplete replay leaves the production result authoritative. A stale replay is discarded from the view. **Previous**, **Next** and **Restart playback** inspect the actual recorded events and preserve their position when navigating.

In `src/search_lab.py`, a prefix assigns an allowed start to each scheduled job so far. The next job extends the prefix. A move that exceeds the configured cap in an occupied hour is rejected. A* ranks by f = g + h, breaking ties by prefix. g is the accumulated exact charge. H1 adds the cheapest allowed run of each remaining job while relaxing their competition for capacity. All feasible completions pay at least H1, and each edge pays at least the minimum it removes, which makes H1 admissible and consistent. The **H1 calculation** gives the actual per-job minima.

**OPEN snapshots and search counts** shows recorded entries in removal order. Each prefix has one parent. The timeline of events counts actions such as generation, pop, expansion and capacity rejection. The UI shows up to 500 events and 30 OPEN entries per snapshot. Production and replay each use cooperative 10-second, 400,000-pop and 100,000-frontier bounds. Infeasible is a proved outcome. A budget stop is inconclusive.

## Recommendations

On **Overview**, choose an appliance in **Appliance recommendations**. Displayed actions correspond to supported conclusions from `src/knowledge.py`. Open **Why this recommendation?** and choose **Recommendation evidence**. **Rule firings** shows forward chaining with actual matched premises and alternate support. The backward tree shows rule IDs, AND premises, OR branches and known or derived evidence. For a concrete multi-hop example, add a fixed air conditioner at 1,200 W for eight hours. Its modeled 9.6 kWh/day and long runtime both support reviewing its use, through K01, K02 and K04.

Only a proof that needs a user observation asks a question. Answers are scoped to the appliance. The start-change proof under **How this plan was calculated** uses optimizer facts. A current proven infeasible result contradicts the verified-run premise. An unrun, stale or exhausted result gives no such proof. Illustrative rules are guidance on the modeled inputs.

## Estimate preview and academic evidence

In **Settings**, use **Preview estimate** under **What-if estimate** to inspect the household flat-rate cost at another rate or billing period. **Apply preview to household** explicitly commits it. It uses the calculator, independently of scheduling.

Other search methods remain covered by internal benchmarks. In the reference case the proof methods reached 12.60 THB and the blind and greedy methods first found 29.40 THB. This is a bounded example. Use the evidence tables for course comparison and separate enumeration leaves from queue effort. The official course rubric and real Windows browser verification remain pending. H2 and F4 remain deferred.
