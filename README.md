# WattWise 2.1 — Intelligent Energy Scheduler

A CSC472 Artificial Intelligence project. WattWise uses **A* heuristic search** to find a minimum modeled electricity charge for flexible household appliances, and symbolic production rules to explain energy-use recommendations.

**Release status:** independently tested 2.1 application candidate; one recommendation wording issue and real-browser acceptance remain open. This is not a fully accepted final release. See [review summary](docs/REVIEW_STATUS.md).

## What it does

- **Overview:** daily energy estimates and evidence-backed recommendations.
- **Appliances:** enter power, duration, operating windows and original times.
- **Smart Planner:** optimize with A*, compare original and optimized plans, view hourly load and optional search reasoning.
- **Settings:** edit tariff, flexible-load cap and quiet hours, reset the example and preview estimates.

## Quick start — Windows / existing environment

Open PowerShell in the repository folder (the directory containing `app.py`). Supply the path to your existing Python environment with Streamlit installed:

```powershell
$Python = (Resolve-Path -LiteralPath (Read-Host 'Python executable in your WattWise environment')).Path
& $Python -B -m streamlit run app.py --server.address=127.0.0.1 --server.port=8502 --browser.gatherUsageStats=false --theme.base=dark --theme.primaryColor="#818CF8" --theme.backgroundColor="#08090F" --theme.secondaryBackgroundColor="#131827" --theme.textColor="#F2F4FF"
```

Open http://127.0.0.1:8502/ and keep PowerShell open. Stop with Ctrl+C. No reinstall is needed for the previously verified environment. If the port is occupied, choose another unused local port and use the matching URL. The app is local-only; no credentials, external AI APIs or database are required.

### Fresh Windows environment

The reviewed Windows reference is CPython 3.12.10 x64, Streamlit 1.67.0, with the pinned packages in `windows-reference/requirements.txt`. The repository does not include Python installers or wheel binaries. If you have the matching approved local wheels, run these commands in the project directory, using a fresh `.venv`:

```powershell
py -3.12 -m venv .venv
$Python = (Resolve-Path .venv\Scripts\python.exe).Path
$WheelDir = (Resolve-Path -LiteralPath (Read-Host 'Directory with approved Windows wheels')).Path
& $Python -m pip --isolated --disable-pip-version-check install --no-index --find-links $WheelDir --only-binary=:all: --require-hashes -r windows-reference/requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed' }
& $Python -m pip check
if ($LASTEXITCODE -ne 0) { throw 'Dependency check failed' }
& $Python -B -m streamlit run app.py --server.address=127.0.0.1 --server.port=8502 --browser.gatherUsageStats=false
```

Without the matching wheel set, a fresh installation needs separately obtained compatible packages; this package does not claim that an online or non-Windows setup has been verified. See [verification runbook](docs/VERIFICATION_RUNBOOK.md) for exact environment and test requirements.

## Demonstration

1. In Settings, reset the editable sample household.
2. Review Appliances, allowed times and the 3,000 W flexible-load cap.
3. In Smart Planner, select Optimize.
4. Open How this plan was calculated, then Replay A* search to see a separately instrumented, result-checked execution.
5. In Overview, open Why this recommendation? to inspect the production rules and inference evidence.

| Reference example | Original | Optimized |
|---|---:|---:|
| Flexible-run charge | THB 25.40 | THB 12.60 |
| Energy | 4.2 kWh | 4.2 kWh |

This is a 50.4% reduction in the **modeled flexible-run charge**, not an entire household bill or a measured energy saving. The example uses simulated prices.

## AI and code

A state is a tuple of start times for scheduled appliances. A successor assigns the next appliance an allowed start that respects the cap. A* ranks candidates by `f = g + h`, where `g` is accumulated charge and `h` is the sum of the cheapest allowed charges for the remaining jobs, relaxing competition for capacity. The heuristic is admissible and consistent. A completed optimal search proves the minimum under the model; an interrupted search is inconclusive.

| File | Purpose |
|---|---|
| `app.py` | Streamlit interface and user workflow |
| `src/models.py` | Input validation and problem representation |
| `src/astar_optimizer.py` | Production A* and uniform-cost search |
| `src/knowledge.py` | Production rules, forward and backward chaining |
| `src/calculator.py` | Energy and cost calculations |
| `src/search_lab.py` | Instrumented replay and internal comparisons |
| `src/evaluation.py` | Independent exhaustive comparison |
| `src/studio.py` | Recommendations and optional reasoning views |
| `src/ui_presentation.py` | Visualization and formatting |
| `.streamlit/config.toml` | Deep Space theme and loopback settings |
| `tests/` | Automated regression suites |

Run the core tests from the project directory with the established environment:

```powershell
& $Python -B -m unittest discover -s tests -p 'test_core*.py' -v
& $Python -B -O -m unittest discover -s tests -p 'test_core*.py' -v
```

For the complete reference test matrix see the [verification runbook](docs/VERIFICATION_RUNBOOK.md).

## Documentation

- [User and code walkthrough](docs/WALKTHROUGH.md)
- [Course alignment](docs/COURSE_MAP.md)
- [Review status and known limitations](docs/REVIEW_STATUS.md)
- [Verification runbook](docs/VERIFICATION_RUNBOOK.md)
- [Attribution](docs/ATTRIBUTION.md)
- [Changelog](CHANGELOG.md)

## Limits

Up to 32 appliances and four flexible jobs; hourly scheduling, modeled constant power and manual tariff inputs. The load cap applies to the flexible jobs, not the entire household. No real device control or measured savings. Course materials, private review logs and team member details are not distributed. No new license is granted by this package.
