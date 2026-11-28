# Changelog

## 2.1 candidate

- Consolidated navigation into Overview, Appliances, Smart Planner and Settings using the Deep Space theme.
- Made production A* the primary planning action and added a separately requested, verified replay below the result.
- Moved existing rule conclusions and proof into appliance recommendations. Settings owns tariffs, one sample reset and the existing what-if estimate.
- Retained the AI engines, locks, configuration and core tests. Adapted the UI-dependent assertions to relocated and removed controls. H2 and F4 remain deferred.

## 2.0.2 Deep Space preview

- Owner-requested black and midnight navy palette with periwinkle/violet accents.
- Recolored search graph and timeline presentation with matching legends; kept rejection and capacity colors semantic.
- All AI logic, dependencies, scenario generation, and existing tests remain byte-identical. Static verification only; browser and Windows regressions remain pending.

## 2.0.2 candidate

- Unified the native Streamlit workspace theme, estimate cards, scheduler results and settings sections.
- Added clearer recorded prefix trees, method-specific priorities, H1 cost terms and ordered OPEN snapshots.
- Displayed measured charge and cost gaps separately from search effort, with no plotted values for missing schedules.
- Exposed rule activation, alternate support, provenance and explicit AND/OR proof branches.
- Preserved the 2.0.1 algorithms, state transitions, dependency pins and original regression tests. H2 and F4 remain deferred.

## 2.0.1 candidate

- Explain a proved infeasible production run in the current flexible appliance’s backward proof.
- Resume search playback and the selected consultation when returning to an unchanged scenario.
- Correct the presenter walkthrough and add a focused correction suite.

## 2.0 candidate

- Added six-page navigation around a single committed household scenario per session. Committing an edit invalidates prior calculations, consultations and search experiments.
- Added appliance-scoped working memory and twelve production rules with forward chaining, goal-directed backward chaining, provenance and alternative proof branches. The five original advice rules remain available under Legacy advice.
- Added search playback for real scheduling transitions and measured A*, UCS, enumeration, BFS, DFS and greedy best-first comparisons. Added reference, flat, zero, infeasible and multi-hop examples.
- After the P0 regression gate, added a flexible-job timeline and load profile, editable invented household presets, an explicit what-if confirmation and quiet-hours constraints.
- Retained the production algorithms, original regression suites and both dependency locks. Added focused suites for inference, search, navigation and scenario extensions.
- Deferred optional H2. The delivery report records pending acceptance checks against this source digest.
