<#
.SYNOPSIS
    Check that a model's answers are still right on the NPU, not only fast: the same fixed prompts, greedy, on the
    NPU and on the CPU as the reference, scored against objective checks.

.DESCRIPTION
    A runtime update can change what a model says without changing how fast it says it. GenieX v0.13.0, for one,
    made W8A8 matmul the default on the Hexagon NPU, which doubled prefill speed and changed the arithmetic the
    activations go through. This is the check that answers "did the answers change?".

    It runs evals/npu-quality/quality.py, which feeds `geniex infer` 22 short prompts (arithmetic, facts, output
    format, code reading, and five tool-call proposals) and 8 questions about one ~2,300-token synthetic document
    (the long-prompt case, where activation quantization would show), each at temperature 0. Every answer is
    checked against the right one, and each variant's text is compared with the CPU's.

    It writes one history record of kind `quality` per model and variant (see BenchQuality.psm1), which
    Compare-BenchStacks.ps1 reports between two stacks, and keeps the raw answers under
    .atlas-local/benchmarks/quality/<timestamp>/ so a changed answer can be read. It records nothing a throughput
    table or the published export would pick up.

    About 5 minutes for the default (Qwen3-4B, cpu and npu). It is a step of the stack-compare suite;
    `Invoke-BenchSuite.ps1 -NoQuality` (or `-Skip npu-quality`) leaves it out.

    Exit codes: 0 ran, 1 the harness failed or printed nothing it could read, 4 a prerequisite is missing
    (GenieX, the model, or the Python environment), which a suite reports as skipped.

.PARAMETER Model
    qwen3-4b (default) or qwen3-1.7b; a list runs each. The model must be in the GenieX cache.

.PARAMETER Variant
    cpu (the reference) and npu by default. npu-fp16 adds the Hexagon FP16 setting that was GenieX's default before
    v0.13.0, to separate a change in the precision from a change in the runtime; it needs a GenieX that has the
    --hex-mm-select flags.

.PARAMETER NoLongContext
    Leave out the document questions (the short prompts only, about half the time).

.PARAMETER Determinism
    Also run the first non-reference variant twice, and report whether greedy decoding repeated itself.

.PARAMETER NoRecord
    Print and keep the raw answers, but write no history record.

.EXAMPLE
    .\Scripts\Invoke-BenchQuality.ps1

.EXAMPLE
    .\Scripts\Invoke-BenchQuality.ps1 -Model qwen3-4b, qwen3-1.7b -Variant cpu, npu, npu-fp16 -Determinism
#>
#requires -Version 7
[CmdletBinding()]
param(
    [ValidateSet('qwen3-4b', 'qwen3-1.7b')][string[]]$Model = @('qwen3-4b'),
    [ValidateSet('cpu', 'npu', 'npu-fp16')][string[]]$Variant = @('cpu', 'npu'),
    [switch]$NoLongContext,
    [switch]$Determinism,
    [switch]$NoRecord,
    # Run on battery anyway; the records are written onAcPower = false
    [switch]$AllowBattery
)

$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
Import-Module (Join-Path $PSScriptRoot 'AtlasBaseline.psm1') -Force
Import-Module (Join-Path $PSScriptRoot 'BenchConditions.psm1') -Force
Import-Module (Join-Path $PSScriptRoot 'BenchQuality.psm1') -Force

$cacheDirs = @{ 'qwen3-4b' = 'unsloth/Qwen3-4B-GGUF'; 'qwen3-1.7b' = 'unsloth/Qwen3-1.7B-GGUF' }

if (-not (Get-Command geniex -ErrorAction SilentlyContinue)) {
    Write-Host 'geniex is not installed; this check drives `geniex infer`.' -ForegroundColor Yellow
    exit 4
}
foreach ($m in $Model) {
    $dir = Join-Path $env:USERPROFILE ".cache/geniex/models/$($cacheDirs[$m])"
    if (-not (Get-ChildItem $dir -Filter '*.gguf' -ErrorAction SilentlyContinue)) {
        Write-Host "No GGUF under $dir. Pull it with: geniex pull $($cacheDirs[$m]):Q4_0 --model-hub hf" -ForegroundColor Yellow
        exit 4
    }
}
$py = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { $py = (Get-Command python -ErrorAction SilentlyContinue).Source }
if (-not $py) { Write-Host 'No Python found (.venv or on PATH).' -ForegroundColor Yellow; exit 4 }

$usesNpu = @($Variant | Where-Object { $_ -ne 'cpu' }).Count -gt 0
$null = Assert-AtlasConditions -Needs $(if ($usesNpu) { @('npu') } else { @() }) -AllowBattery:$AllowBattery

$state = Get-AtlasState
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$outDir = Join-Path $root ".atlas-local/benchmarks/quality/$stamp"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
$results = Join-Path $outDir 'results.jsonl'
$summaryPath = Join-Path $outDir 'summary.json'
$script = Join-Path $root 'evals/npu-quality/quality.py'

$runArgs = @($script, 'run', '--out', $results, '--models', ($Model -join ','), '--variants', ($Variant -join ','))
if ($NoLongContext) { $runArgs += '--no-longctx' }
if ($Determinism) { $runArgs += '--determinism' }

Write-Host ("Output quality: {0} on {1}  (stack {2}, GenieX {3})" -f ($Model -join ', '), ($Variant -join ', '), (Get-AtlasShortId $state.id), $state.geniex.version) -ForegroundColor Cyan
$env:PYTHONUTF8 = '1'
& $py @runArgs
if ($LASTEXITCODE -ne 0) { Write-Host "quality.py run failed with exit code $LASTEXITCODE." -ForegroundColor Red; exit 1 }
& $py $script summarize $results --json $summaryPath
if ($LASTEXITCODE -ne 0 -or -not (Test-Path $summaryPath)) { Write-Host 'quality.py summarize failed.' -ForegroundColor Red; exit 1 }

$summary = Get-Content $summaryPath -Raw | ConvertFrom-Json
if (-not $summary.runs -or $summary.unparsed -eq $summary.runs) {
    Write-Host 'No generation printed a stats line, so GenieX output may have changed format; see quality.py parse_output.' -ForegroundColor Red
    exit 1
}
if ($summary.nonzeroExit -or $summary.unparsed -or $summary.empty) {
    Write-Host ("Warning: {0} non-zero exit(s), {1} generation(s) without a stats line, {2} empty answer(s). The records are written invalid." -f $summary.nonzeroExit, $summary.unparsed, $summary.empty) -ForegroundColor Yellow
}

if (-not $NoRecord) {
    Add-AtlasQualityRecords -State $state -Summary $summary -HarnessVersion $state.geniex.version -ResultsPath ($results -replace '\\', '/')
    Write-Host "Recorded in the benchmark history under stack $(Get-AtlasShortId $state.id); raw answers in $outDir"
}
else { Write-Host "Not recorded (-NoRecord); raw answers in $outDir" }

Write-Host ''
$shown = foreach ($m in $summary.models.PSObject.Properties) {
    foreach ($v in $m.Value.PSObject.Properties) {
        [pscustomobject]@{ kind = 'quality'; model = $summary.modelNames.($m.Name); compute = $v.Name; valid = $true
                           quality = [pscustomobject]@{ parts = $v.Value.parts; decodeTokS = $v.Value.decodeTokS } }
    }
}
$rows = @(Get-AtlasQualityRows -Records @($shown))
$rows | Format-Table -AutoSize -Property @{ n = 'Model'; e = { $_.Model -replace '^.*/', '' } }, Variant, Short, Tools, LongContext, SameAsCpu, Decode | Out-String | Write-Host
Write-Host 'Short and LongContext are checks passed. SameAsCpu is answers identical to the CPU: short and long-context.'

# Wrong answers are a result; a generation that did not run is a failure.
if ($summary.nonzeroExit -or $summary.unparsed -or $summary.empty) { exit 1 }
