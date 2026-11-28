# Independent Windows verification runbook

This runbook describes the original controlled test process; it is not required for a routine local launch. The public package has updated documentation and a regenerated manifest. Original candidate review evidence applies to its original hash, not to this repackaging.

## Windows setup and verification

Use PowerShell 7 on the designated Windows x64 laptop. Each authorized implementer or reviewer has one fresh local installation in a separate workspace. Use the private approval record to identify the actual CPython executable and wheel directory. Use a new venv and evidence directory assigned to this execution outside the extracted candidate. Stop on a mismatch, failed command, denied operation or timeout. Preserve the failed evidence. The connected host may run local-only installation and automated tests.

### 1. Verify inputs before creating the environment

Verify the candidate archive SHA-256 against its delivery record, then safely extract it into a new directory. From the directory containing app.py, run the blocks below in the same PowerShell session. Enter absolute local paths at the prompts. Check that source, wheel store, evidence directory and venv are separate, ordinary paths without links or reparse points. Complete the D3-B checks of the approved metadata, compatible native tags and dependency closure against the local wheel bytes. The Windows lock is **windows-reference/requirements.txt**.

~~~powershell
$ErrorActionPreference = 'Stop'
$WattWisePython = (Resolve-Path -LiteralPath (Read-Host 'Approved Python executable')).Path
$WheelDir = (Resolve-Path -LiteralPath (Read-Host 'Approved wheel directory')).Path
$NewVenv = [IO.Path]::GetFullPath((Read-Host 'Approved unused venv path'))
$EvidenceDir = [IO.Path]::GetFullPath((Read-Host 'New evidence directory'))
if ((Test-Path -LiteralPath $NewVenv) -or (Test-Path -LiteralPath $EvidenceDir)) { throw 'Used destination' }
$Lock = (Resolve-Path -LiteralPath 'windows-reference/requirements.txt').Path
$WheelManifest = (Resolve-Path -LiteralPath 'windows-reference/wheel-manifest.json').Path
function Verify-Hash($Path, $Expected) {
    if ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -ne $Expected) { throw "SHA-256 mismatch at $Path" }
}
function Check-Native([int]$Code) { if ($Code -ne 0) { throw "Command failed with exit $Code" } }
Verify-Hash $WattWisePython '4d6f5f81a4bca11191c4c7c6b43632694d0a4ce74e068619d8fdc161d469859a'
& $WattWisePython -I -S -B -c "import sys,sysconfig; print(sys.version); sys.exit(0 if sys.version_info[:3]==(3,12,10) and sys.implementation.name=='cpython' and sysconfig.get_platform()=='win-amd64' else 1)"
Check-Native $LASTEXITCODE
foreach ($line in Get-Content -LiteralPath 'MANIFEST.sha256') {
    if ($line -notmatch '^([0-9a-fA-F]{64})  (.+)$') { throw 'Invalid source manifest' }
    Verify-Hash $Matches[2] $Matches[1]
}
Verify-Hash $Lock '62f6e663c89e414e126cbc11cb3aba00593282f088572a4ebea01e2fbfd71b52'
Verify-Hash $WheelManifest '6f8b1590753439ac12f231e0db5fd72ca19471b8686e353d784c7a0089d25549'
$Wheels = @(Get-Content -LiteralPath $WheelManifest -Raw | ConvertFrom-Json)
$Local = @(Get-ChildItem -LiteralPath $WheelDir -Force)
if ($Wheels.Count -ne 34 -or $Local.Count -ne 34 -or (Compare-Object $Local.Name $Wheels.filename)) { throw 'Wheel inventory mismatch' }
if (($Local | Measure-Object Length -Sum).Sum -ne 86775174) { throw 'Wheel size total mismatch' }
foreach ($w in $Wheels) {
    $file = Get-Item -LiteralPath (Join-Path $WheelDir $w.filename)
    if ($file.PSIsContainer -or ($file.Attributes -band [IO.FileAttributes]::ReparsePoint) -or $file.Length -ne $w.size) { throw 'Invalid wheel file' }
    Verify-Hash $file.FullName $w.sha256
}
New-Item -ItemType Directory -Path $EvidenceDir | Out-Null
~~~

### 2. Install from the approved wheels and test the missing-wheel stop

~~~powershell
Start-Transcript -Path (Join-Path $EvidenceDir 'setup.log') -NoClobber
try {
    & $WattWisePython -m venv $NewVenv
    Check-Native $LASTEXITCODE
    $VenvPython = (Resolve-Path -LiteralPath (Join-Path $NewVenv 'Scripts/python.exe')).Path
    & $VenvPython -m pip --version
    Check-Native $LASTEXITCODE
    & $VenvPython -m pip --isolated --disable-pip-version-check install --no-input --no-cache-dir --no-index --find-links $WheelDir --only-binary=:all: --require-hashes -r $Lock
    Check-Native $LASTEXITCODE
    & $VenvPython -m pip check
    Check-Native $LASTEXITCODE
    $frozen = & $VenvPython -m pip freeze --local
    Check-Native $LASTEXITCODE
    $frozen | Set-Content (Join-Path $EvidenceDir 'freeze.txt')
    $normalized = @($frozen | ForEach-Object { $_.ToLowerInvariant() -replace '[-_.]+(?=[^=]*==)', '-' })
    $expected = @($Wheels | ForEach-Object { "$($_.project)==$($_.version)" })
    if (Compare-Object $normalized $expected) { throw 'Installed inventory differs from lock' }
    $version = & $VenvPython -m streamlit version
    Check-Native $LASTEXITCODE
    if ($version -ne 'Streamlit, version 1.67.0') { throw 'Unexpected Streamlit version' }
    $empty = (New-Item -ItemType Directory (Join-Path $EvidenceDir 'missing-wheel-fixture')).FullName
    $negativeLog = Join-Path $EvidenceDir 'negative.log'
    & $VenvPython -m pip --isolated --disable-pip-version-check install --dry-run --ignore-installed --no-input --no-cache-dir --no-index --find-links $empty --only-binary=:all: --require-hashes -r $Lock *> $negativeLog
    $negativeExit = $LASTEXITCODE
    if ($negativeExit -eq 0 -or !(Select-String -Quiet -Path $negativeLog -Pattern 'No matching distribution found')) { throw 'Missing-wheel fixture failed to stop as expected' }
} finally { Stop-Transcript }
~~~

### 3. Run each suite once

Run from the candidate root. Discovery must find 32 named core tests in each mode and all 11 original dashboard tests. The additional education, studio and extensions suites add 8, 3 and 6 tests respectively. The correction suite adds 8 targeted tests and the presentation suite adds 6. On 2.1, UI-dependent assertions follow the four workspaces. The separate delivery evidence records the exact untouched Deep Space baseline suites and the per-test mapping. Each core run must finish 500 actual comparisons with seed 4722026, five families of 100 and the same case hash. Any skipped case, exception, timeout or disagreement leaves the corresponding gate open.

~~~powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONIOENCODING = 'utf-8'
function Run-Suite($Name, [string[]]$Arguments, [int]$Count) {
    $run = (New-Item -ItemType Directory (Join-Path $EvidenceDir $Name)).FullName
    $env:WATTWISE_EVIDENCE = $run
    $stdout = Join-Path $run 'stdout.log'
    $stderr = Join-Path $run 'stderr.log'
    $proc = Start-Process -FilePath $VenvPython -ArgumentList $Arguments -WindowStyle Hidden -PassThru -RedirectStandardOutput $stdout -RedirectStandardError $stderr
    if (!$proc.WaitForExit(120000)) { $proc.Kill($true); $proc.WaitForExit(); throw "$Name exceeded 120 seconds" }
    Check-Native $proc.ExitCode
    $log = Get-Content -LiteralPath $stderr -Raw
    $ids = @([regex]::Matches($log, '(?m)^test_\w+ \(([^)]+)\) \.\.\.') | ForEach-Object { $_.Groups[1].Value })
    if ($ids.Count -ne $Count -or $log -notmatch "Ran $Count tests? in" -or $log -notmatch '(?m)^OK\s*$' -or $log -match '(?im)\.\.\. skipped') { throw "$Name discovery or result mismatch" }
    $ids | Set-Content (Join-Path $run 'ids.txt')
}
Run-Suite normal @('-B','-m','unittest','discover','-s','tests','-p','test_core*.py','-v') 32
Run-Suite optimized @('-B','-O','-m','unittest','discover','-s','tests','-p','test_core*.py','-v') 32
Run-Suite dashboard @('-B','-m','unittest','discover','-s','tests','-p','test_dashboard.py','-v') 11
Run-Suite education @('-B','-m','unittest','discover','-s','tests','-p','test_education.py','-v') 8
Run-Suite studio @('-B','-m','unittest','discover','-s','tests','-p','test_studio.py','-v') 3
Run-Suite extensions @('-B','-m','unittest','discover','-s','tests','-p','test_extensions.py','-v') 6
Run-Suite corrections @('-B','-m','unittest','discover','-s','tests','-p','test_corrections.py','-v') 8
Run-Suite ui-polish @('-B','-m','unittest','discover','-s','tests','-p','test_ui_polish.py','-v') 6
if (Compare-Object (Get-Content "$EvidenceDir/normal/ids.txt") (Get-Content "$EvidenceDir/optimized/ids.txt")) { throw 'Core test ID mismatch' }
foreach ($mode in 'normal','optimized') {
    Verify-Hash "$EvidenceDir/$mode/cases.jsonl" '3fe2fb0734aa8e2432e0af982c3994faa2f5b0f7dfa24514fa73f05c0e2de0b6'
    $summary = Get-Content "$EvidenceDir/$mode/summary.json" -Raw | ConvertFrom-Json
    if ($summary.completed -ne 500 -or $summary.seed -ne 4722026) { throw 'Incomplete comparisons' }
}
~~~

### 4. Verify the offline browser separately

The owner or custodian supplies a Windows context with external connectivity unavailable and loopback available. Record network status, candidate SHA-256, interpreter and browser versions. Stop on a port conflict or unavailable isolation. Keep the existing security settings. Start one owned server in the first console for the authorized test window.

~~~powershell
Get-NetConnectionProfile | Select-Object IPv4Connectivity,IPv6Connectivity
if (Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object LocalPort -eq 8501) { throw 'Port 8501 already in use' }
& $VenvPython -B -m streamlit run app.py --server.address=127.0.0.1 --server.port=8501 --server.headless=true --browser.gatherUsageStats=false
Check-Native $LASTEXITCODE
~~~

From a second console, run `Get-NetTCPConnection -State Listen -LocalPort 8501`. Verify the only listener is 127.0.0.1 and its PID belongs to the server just launched. Verify `(Invoke-WebRequest 'http://127.0.0.1:8501/' -TimeoutSec 5).StatusCode` is 200. Open that local URL in the real browser. Check the four workspaces at desktop and narrow widths, including keyboard focus and readable charts. Reset the sample in Settings. In Smart Planner capture the reference, then request the replay and check that navigation preserves the playback step. Verify flat and zero tariffs through Edit rates and limits. For a proven infeasible case set cap to 500 W and confirm saving without an original schedule. Inspect current optimizer evidence under How this plan was calculated. In Overview test relevant recommendation questions and scoped evidence. Exercise duplicate-name CRUD, invalid drafts, original schedule conflicts, reset after selecting another row, independent sessions, quiet hours and what-if. Capture genuine evidence of these flows. Stop only the owned server with Ctrl+C within 20 minutes. Record shutdown and verify the listener is gone.

## Interpreting results

A fresh browser session starts with the three sample appliances. Edits live in memory. Entering an editor hides schedule results. Save validates and clears both prior results. Cancel restores the committed scenario. The scheduler preset fills all 24 draft hours and leaves the household flat rate independent. The original-start confirmation permits valid jobs to be saved when the baseline is unavailable.

The household estimate uses a flat rate and rounds after aggregation. Scheduling applies hourly prices only to flexible runs. The fixture moves 4.2 kWh to cheaper slots, reducing the modeled charge from 25.40 to 12.60 THB. At a uniform 4 THB/kWh both schedules cost 16.80 THB. At zero the absolute difference is zero and the percentage is unavailable. The sample extends its first tariff through hours 0–16. A* uses independent remaining-job cost minima. UCS uses zero heuristic. Enumeration checks complete assignments independently. Only a completed proof establishes an optimum.
