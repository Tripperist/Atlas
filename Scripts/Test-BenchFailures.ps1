<#
.SYNOPSIS
    Check that a benchmark in which some runs fail says so, without running a benchmark.

.DESCRIPTION
    Copies the harnesses into a temporary folder laid out like the repository and gives them
    stand-ins that fail on request: llama-bench, geniex, and the Python programs behind the
    ONNX Runtime GenAI and output-quality scripts. For each it checks that a partial failure
    exits non-zero and prints the error, and that what did finish is kept:

      * Invoke-BenchOrtGenAi.ps1, alone and as a suite step (which must read 'failed');
      * Invoke-BenchControl.ps1;
      * Invoke-BenchCanary.ps1, which must not report ok, nor leave a reference record;
      * Invoke-BenchDecode.ps1, which must not record a throughput for a run that had none;
      * Invoke-BenchPlacement.ps1 and Invoke-BenchQuality.ps1.

    Not covered: Invoke-BenchFoundry.ps1, Invoke-BenchFoundryContext.ps1 and
    Invoke-BenchToolCalling.ps1, which need a running Foundry service.

    Records go to a temporary history and are marked as measured on battery. Needs python on
    PATH. Exit code is the number of failures.

.EXAMPLE
    .\Scripts\Test-BenchFailures.ps1
#>
#requires -Version 7
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$tmp = Join-Path ([System.IO.Path]::GetTempPath()) ("atlas-failures-test-" + [guid]::NewGuid().ToString('N').Substring(0, 8))
$repo = Join-Path $tmp 'repo'; $scripts = Join-Path $repo 'Scripts'; $bin = Join-Path $tmp 'bin'; $home_ = Join-Path $tmp 'home'
New-Item -ItemType Directory -Force -Path $scripts, $bin, (Join-Path $repo 'src/setup'), (Join-Path $repo 'evals/npu-quality'), (Join-Path $repo 'model') | Out-Null
Copy-Item (Join-Path $PSScriptRoot '*.ps1'), (Join-Path $PSScriptRoot '*.psm1'), (Join-Path $PSScriptRoot 'bench-control.json') $scripts

$history = Join-Path $tmp 'history.jsonl'
$env:ATLAS_HISTORY_PATH = $history
$env:ATLAS_TEST_ON_BATTERY = '1'
$oldPath = $env:PATH; $oldProfile = $env:USERPROFILE
$fail = 0
function Check([string]$Name, [bool]$Ok, [string]$Detail = '') {
    if (-not $Ok) { $script:fail++ }
    '  {0}  {1}{2}' -f $(if ($Ok) { 'ok  ' } else { 'FAIL' }), $Name, $(if (-not $Ok -and $Detail) { "`n$Detail" } else { '' })
}
function Run([string]$Script, [string]$ArgText) {
    # `pwsh -Command` reports 0 or 1 from $?, so pass the script's own exit code through
    $path = Join-Path $scripts $Script
    $out = (& pwsh -NoProfile -Command "& '$path' $ArgText; if (`$?) { exit 0 } else { exit `$(if (`$LASTEXITCODE) { `$LASTEXITCODE } else { 1 }) }" 2>&1 | Out-String)
    [pscustomobject]@{ Output = ($out -replace '\x1b\[[0-9;]*[a-zA-Z]', ''); Exit = $LASTEXITCODE }
}
function Records { if (Test-Path $history) { @(Get-Content $history | ForEach-Object { $_ | ConvertFrom-Json }) } else { @() } }
function Reset-History { Remove-Item $history -Force -ErrorAction SilentlyContinue }

try {
    # ---------------------------------------------------------------- stand-ins
    # ONNX Runtime GenAI: call number STUB_FAIL_CALL raises, the others report a result
    Set-Content (Join-Path $repo 'src/setup/bench_ort_genai.py') @'
import json, os, sys
from pathlib import Path
counter = Path(os.environ["STUB_COUNTER"])
n = int(counter.read_text()) + 1 if counter.exists() else 1
counter.write_text(str(n))
if str(n) == os.environ.get("STUB_FAIL_CALL"):
    print("Traceback (most recent call last):", file=sys.stderr)
    print('  File "stub.py", line 1, in <module>', file=sys.stderr)
    print("RuntimeError: stub graph failure", file=sys.stderr)
    sys.exit(1)
result = {"decodeTps": 10.0, "prefillTps": 100.0, "ttftSeconds": 1.0, "loadSeconds": 1.0,
          "n": 1, "decodeStdev": 0.0, "decodeReps": [10.0], "versions": {}}
Path(sys.argv[sys.argv.index("--json-out") + 1]).write_text(json.dumps(result))
'@
    # llama-bench: fails for the -ngl value in STUB_FAIL_NGL (99 is the GPU)
    $llama = Join-Path $bin 'llama-bench-stub.cmd'
    Set-Content $llama @'
@echo off
echo %* | findstr /C:"-ngl %STUB_FAIL_NGL% " >nul && (echo stub: device lost 1>&2 & exit /b 1)
echo [{"n_prompt":256,"n_gen":0,"avg_ts":100.0,"stddev_ts":1.0,"backends":"stub","build_commit":"stub","n_threads":1},{"n_prompt":0,"n_gen":32,"avg_ts":10.0,"stddev_ts":1.0,"backends":"stub","build_commit":"stub","n_threads":1}]
'@
    # geniex: fails on --compute gpu
    Set-Content (Join-Path $bin 'geniex.cmd') @'
@echo off
if "%1"=="version" (echo Version: v0.0.0 & exit /b 0)
echo %* | findstr /C:"--compute gpu" >nul && (echo Error: stub device lost & exit /b 1)
echo stub answer
echo -- 10.0 tok/s * 16 tok * 0.1 s first token --
'@
    # output quality: STUB_NONZERO generations exited non-zero
    Set-Content (Join-Path $repo 'evals/npu-quality/quality.py') @'
import json, os, sys
from pathlib import Path
if sys.argv[1] == "run":
    Path(sys.argv[sys.argv.index("--out") + 1]).write_text("{}\n")
else:
    part = {"parts": {"short": {"passed": 1, "total": 1, "byCategory": {"tool": [1, 1]}}}, "decodeTokS": 10}
    summary = {"runs": 2, "unparsed": 0, "empty": 0, "nonzeroExit": int(os.environ.get("STUB_NONZERO", "0")),
               "models": {"qwen3-4b": {"cpu": part}}, "modelNames": {"qwen3-4b": "stub"}}
    Path(sys.argv[sys.argv.index("--json") + 1]).write_text(json.dumps(summary))
'@
    foreach ($d in 'Qwen3-0.6B-GGUF', 'Qwen3-4B-GGUF') {
        $m = Join-Path $home_ ".cache/geniex/models/unsloth/$d"
        New-Item -ItemType Directory -Force -Path $m | Out-Null
        Set-Content (Join-Path $m 'stub-Q4_0.gguf') 'stub'
    }
    $gguf = (Join-Path $home_ '.cache/geniex/models/unsloth/Qwen3-0.6B-GGUF/stub-Q4_0.gguf')
    $env:PATH = "$bin;$oldPath"
    $env:STUB_COUNTER = Join-Path $tmp 'counter'

    # ------------------------------------------------------------ ONNX Runtime
    Write-Host 'Invoke-BenchOrtGenAi.ps1' -ForegroundColor Cyan
    $ortArgs = "-Runtime python -CpuOnly -Rounds 3 -AllowBattery -ModelDir '$(Join-Path $repo 'model')'"
    $env:STUB_FAIL_CALL = '3'
    $r = Run 'Invoke-BenchOrtGenAi.ps1' $ortArgs
    Check 'a failed round exits 1 and says how many failed' (($r.Exit -eq 1) -and ($r.Output -match '1 of 3 run\(s\) failed')) $r.Output
    Check 'the error of the failed round is printed, without its stack lines' (($r.Output -match 'RuntimeError: stub graph failure') -and ($r.Output -notmatch 'File "stub\.py"')) $r.Output
    Check 'the two rounds that finished are recorded' ((Records).Count -eq 2) "$((Records).Count) record(s)"
    Reset-History; Remove-Item $env:STUB_COUNTER; $env:STUB_FAIL_CALL = ''
    $r = Run 'Invoke-BenchOrtGenAi.ps1' $ortArgs
    Check 'with no failure it exits 0' (($r.Exit -eq 0) -and ((Records).Count -eq 3)) $r.Output

    # the case that was missed: the suite called this step ok
    $suites = Join-Path $tmp 'suites'; $runs = Join-Path $tmp 'runs'
    New-Item -ItemType Directory -Force -Path $suites, $runs | Out-Null
    @{ description = 'stub'; steps = @(@{ id = 'ort'; script = 'Invoke-BenchOrtGenAi.ps1'; estimateMinutes = 1; needs = @('cpu')
                args = @{ Runtime = @('python'); CpuOnly = $true; Rounds = 2; ModelDir = (Join-Path $repo 'model') } }) } |
        ConvertTo-Json -Depth 5 | Set-Content (Join-Path $suites 'stub.json')
    Reset-History; Remove-Item $env:STUB_COUNTER; $env:STUB_FAIL_CALL = '2'
    $r = Run 'Invoke-BenchSuite.ps1' "-Suite stub -NoCanary -AllowBattery -SuiteDir '$suites' -RunsDir '$runs'"
    $step = Get-Content (Join-Path (Get-ChildItem $runs -Directory | Select-Object -Last 1).FullName 'steps.json') -Raw | ConvertFrom-Json
    Check 'as a suite step it reads failed, keeps its record, and fails the suite' (($r.Exit -eq 1) -and ($step.status -eq 'failed') -and ($step.records -eq 1)) $r.Output
    $env:STUB_FAIL_CALL = ''

    # ------------------------------------------------------ control and canary
    Write-Host ''
    Write-Host 'Invoke-BenchControl.ps1 and Invoke-BenchCanary.ps1' -ForegroundColor Cyan
    Reset-History; $env:STUB_FAIL_NGL = '99'
    $r = Run 'Invoke-BenchControl.ps1' "-LlamaBenchPath '$llama' -ModelPath '$gguf' -Rounds 2 -AllowBattery"
    Check 'control: failed GPU runs exit 1, and the CPU runs are recorded' (($r.Exit -eq 1) -and ($r.Output -match '2 of 4 run\(s\) failed') -and ($r.Output -match 'stub: device lost') -and ((Records).Count -eq 2)) $r.Output

    Reset-History; $env:USERPROFILE = $home_
    $r = Run 'Invoke-BenchCanary.ps1' "-LlamaBenchPath '$llama' -AllowBattery"
    Check 'canary: failed runs exit 1 and say INCOMPLETE, not ok' (($r.Exit -eq 1) -and ($r.Output -match 'INCOMPLETE: 2 of 4')) $r.Output
    Check 'canary: its records are marked incomplete' ((@(Records).Count -eq 2) -and (@(Records | Where-Object canaryVerdict -NE 'incomplete').Count -eq 0))
    Reset-History; $env:STUB_FAIL_NGL = ''
    $r = Run 'Invoke-BenchCanary.ps1' "-LlamaBenchPath '$llama' -AllowBattery"
    Check 'canary: with no failure it exits 0' (($r.Exit -eq 0) -and ($r.Output -notmatch 'INCOMPLETE')) $r.Output
    $env:USERPROFILE = $oldProfile

    # ------------------------------------------------------------------ geniex
    Write-Host ''
    Write-Host 'Invoke-BenchDecode.ps1, Invoke-BenchPlacement.ps1 and Invoke-BenchQuality.ps1' -ForegroundColor Cyan
    Reset-History
    $r = Run 'Invoke-BenchDecode.ps1' "-Model stub/model -Compute cpu,gpu -Repeat 1 -NoUtilization -AllowBattery -CsvPath '$(Join-Path $tmp 'decode.csv')'"
    Check 'decode: a run with no throughput exits 1 and prints why' (($r.Exit -eq 1) -and ($r.Output -match '1 of 2 run\(s\) failed') -and ($r.Output -match 'stub device lost')) $r.Output
    Check 'decode: only the run that worked is in the history' ((@(Records).Count -eq 1) -and ((Records)[0].compute -eq 'cpu') -and ((Records)[0].tokPerSec -eq 10)) (Records | ConvertTo-Json -Depth 3)
    Check 'decode: the CSV keeps both runs' (@(Import-Csv (Join-Path $tmp 'decode.csv')).Count -eq 2)

    $r = Run 'Invoke-BenchPlacement.ps1' '-Model stub/model -Compute cpu,gpu -AllowBattery'
    Check 'placement: a failed run exits 1 and prints why' (($r.Exit -eq 1) -and ($r.Output -match '1 of 2 run\(s\) failed') -and ($r.Output -match 'stub device lost')) $r.Output

    $env:USERPROFILE = $home_; $env:STUB_NONZERO = '1'
    $r = Run 'Invoke-BenchQuality.ps1' '-Variant cpu -NoRecord -AllowBattery'
    Check 'quality: a generation that did not run exits 1' (($r.Exit -eq 1) -and ($r.Output -match '1 non-zero exit')) $r.Output
    $env:STUB_NONZERO = '0'
    $r = Run 'Invoke-BenchQuality.ps1' '-Variant cpu -NoRecord -AllowBattery'
    Check 'quality: with every generation run it exits 0' ($r.Exit -eq 0) $r.Output

    Write-Host ''
    if ($fail) { Write-Host "$fail FAILED" -ForegroundColor Red } else { Write-Host 'all checks passed' -ForegroundColor Green }
    exit $fail
}
finally {
    $env:PATH = $oldPath; $env:USERPROFILE = $oldProfile
    Remove-Item Env:ATLAS_HISTORY_PATH, Env:ATLAS_TEST_ON_BATTERY, Env:STUB_COUNTER, Env:STUB_FAIL_CALL, Env:STUB_FAIL_NGL, Env:STUB_NONZERO -ErrorAction SilentlyContinue
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
}
