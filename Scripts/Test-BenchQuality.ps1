<#
.SYNOPSIS
    Check the output-quality records and their comparison, without running a model.

.DESCRIPTION
    Builds summaries like the ones `quality.py summarize --json` writes and checks that BenchQuality.psm1:

      * writes one record of kind quality per model and variant, with the checks and no speed figure;
      * writes the records invalid, with the reason, when a generation crashed or printed nothing it could read;
      * turns records into the rows people read (checks passed, how many answers match the CPU's);
      * compares two stacks: same, better, worse, and "prompt set differs" when the counts cannot be compared;
        never uses battery or invalid records, and says nothing about a model only one stack was checked on.

    And that a quality record can never reach a speed comparison or the published export, and that
    Compare-BenchStacks.ps1 prints the quality table and calls out a worse result. Everything is written to a
    temporary history. Exit code is the number of failures.

.EXAMPLE
    .\Scripts\Test-BenchQuality.ps1
#>
#requires -Version 7
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
Import-Module (Join-Path $PSScriptRoot 'AtlasBaseline.psm1') -Force
Import-Module (Join-Path $PSScriptRoot 'BenchCompare.psm1') -Force
Import-Module (Join-Path $PSScriptRoot 'BenchQuality.psm1') -Force
Import-Module (Join-Path $PSScriptRoot 'BenchExport.psm1') -Force
$fail = 0
function Check([string]$Name, [bool]$Ok, [string]$Detail = '') {
    if (-not $Ok) { $script:fail++ }
    '  {0}  {1}{2}' -f $(if ($Ok) { 'ok  ' } else { 'FAIL' }), $Name, $(if (-not $Ok -and $Detail) { "   $Detail" } else { '' })
}

$tmp = Join-Path ([System.IO.Path]::GetTempPath()) ("atlas-quality-test-" + [guid]::NewGuid().ToString('N').Substring(0, 8) + '.jsonl')
$env:ATLAS_HISTORY_PATH = $tmp

function Summary([int]$Short = 19, [int]$Ctx = 8, [string]$PromptSet = '1', [int]$Unparsed = 0) {
    @{
        promptSet = $PromptSet; modelNames = @{ 'qwen3-4b' = 'unsloth/Qwen3-4B-GGUF:Q4_0' }; runs = 60; nonzeroExit = 0; unparsed = $Unparsed; empty = 0
        models = @{ 'qwen3-4b' = @{
            cpu = @{ parts = @{
                short = @{ passed = 18; total = 22; byCategory = @{ tool = @(5, 5) } }
                longctx = @{ passed = 8; total = 8; byCategory = @{} } }; decodeTokS = 35.1 }
            npu = @{ parts = @{
                short = @{ passed = $Short; total = 22; byCategory = @{ tool = @(5, 5) }; identicalToReference = 19; comparedToReference = 22; prefixShare = 0.93; worseThanReference = @(); betterThanReference = @() }
                longctx = @{ passed = $Ctx; total = 8; byCategory = @{}; identicalToReference = 8; comparedToReference = 8; prefixShare = 1.0; worseThanReference = @(); betterThanReference = @() } }
                decodeTokS = 36.2; repeatIdentical = @(22, 22) }
        } }
    } | ConvertTo-Json -Depth 12 | ConvertFrom-Json
}
$stackA = @{ id = ('a1' * 32) }

try {
    Write-Host 'Writing records' -ForegroundColor Cyan
    Add-AtlasQualityRecords -State $stackA -Summary (Summary) -HarnessVersion 'v0.13.0' -ResultsPath 'x/results.jsonl'
    $recs = @(Get-AtlasBenchmarkHistory -Kind quality)
    Check 'one record per model and variant, kind quality' (($recs.Count -eq 2) -and (@($recs.compute | Sort-Object) -join ',' -eq 'cpu,npu') -and ($recs.kind -notcontains 'benchmark'))
    $npu = $recs | Where-Object compute -EQ 'npu'
    Check 'the model is the GenieX model name; harness, version, seed and counts are recorded' (($npu.model -eq 'unsloth/Qwen3-4B-GGUF:Q4_0') -and ($npu.harness -eq 'geniex infer') -and ($npu.harnessVersion -eq 'v0.13.0') -and ($npu.seed -eq 1) -and ($npu.n -eq 30))
    Check 'the checks, the prompt set and the raw-answers path are in the record' (($npu.quality.parts.short.passed -eq 19) -and ($npu.quality.parts.longctx.total -eq 8) -and ($npu.quality.promptSet -eq '1') -and ($npu.qualityResults -eq 'x/results.jsonl'))
    Check 'no speed figure: it can never reach a throughput table' (($null -eq $npu.tokPerSec) -and ($null -eq $npu.prefillTps) -and ($null -eq $npu.firstTokenS))
    Check 'a clean run is valid' (($npu.valid -ne $false))

    Add-AtlasQualityRecords -State $stackA -Summary (Summary -Unparsed 2) -HarnessVersion 'v0.13.0'
    $bad = @(Get-AtlasBenchmarkHistory -Kind quality) | Select-Object -Last 2
    Check 'a run with an unreadable generation is written invalid, with the reason' ((($bad.valid | Select-Object -Unique) -eq $false) -and ($bad[0].validReason -match '2 generation\(s\) printed no stats line')) "$($bad[0].validReason)"
    Remove-Item $tmp -Force

    Write-Host ''
    Write-Host 'Rows' -ForegroundColor Cyan
    Add-AtlasQualityRecords -State $stackA -Summary (Summary) -HarnessVersion 'v0.13.0'
    $rows = @(Get-AtlasQualityRows -Records @(Get-AtlasBenchmarkHistory -Kind quality))
    $r = $rows | Where-Object Variant -EQ 'npu'
    Check 'checks passed, tool checks, and the answers that match the CPU' (($r.Short -eq '19/22') -and ($r.Tools -eq '5/5') -and ($r.LongContext -eq '8/8') -and ($r.SameAsCpu -eq '19/22 and 8/8') -and ($r.Decode -eq 36.2)) ($r | Out-String)
    Check 'the reference has no agreement figure' ((($rows | Where-Object Variant -EQ 'cpu').SameAsCpu) -eq '')
    Check 'no records, no rows' (@(Get-AtlasQualityRows -Records @()).Count -eq 0)

    Write-Host ''
    Write-Host 'Comparing two stacks' -ForegroundColor Cyan
    $n = 0
    function Q([string]$Stack, [string]$Compute, [int]$Short, [int]$Ctx = 8, $Ac = $true, $Valid = $true, [string]$Set = '1', [string]$Model = 'unsloth/Qwen3-4B-GGUF:Q4_0') {
        $script:n++
        [pscustomobject]@{
            kind = 'quality'; stateId = $Stack; model = $Model; compute = $Compute; onAcPower = $Ac; valid = $Valid
            ts = (Get-Date '2026-12-01').AddMinutes($script:n).ToString('o')
            quality = [pscustomobject]@{ promptSet = $Set; parts = [pscustomobject]@{
                short = [pscustomobject]@{ passed = $Short; total = 22; identicalToReference = 19; comparedToReference = 22 }
                longctx = [pscustomobject]@{ passed = $Ctx; total = 8 } } }
        }
    }
    function Part($rows, [string]$Compute, [string]$Part) { $rows | Where-Object { $_.Compute -eq $Compute -and $_.Part -eq $Part } | Select-Object -First 1 }
    $set = @((Q 'aaa' 'npu' 19), (Q 'bbb' 'npu' 19), (Q 'aaa' 'cpu' 18), (Q 'bbb' 'cpu' 18))
    $c = @(Compare-AtlasQuality -Records $set -From aaa -To bbb)
    Check 'equal counts are the same, for the short and the long-context part' (($c.Count -eq 4) -and ((Part $c 'npu' 'short').Verdict -eq 'same') -and ((Part $c 'npu' 'longctx').Verdict -eq 'same'))
    $c = @(Compare-AtlasQuality -Records @((Q 'aaa' 'npu' 19), (Q 'bbb' 'npu' 16)) -From aaa -To bbb)
    Check 'fewer checks passed is worse, with the counts' (((Part $c 'npu' 'short').Verdict -eq 'worse') -and ((Part $c 'npu' 'short').FromPassed -eq 19) -and ((Part $c 'npu' 'short').ToPassed -eq 16))
    $c = @(Compare-AtlasQuality -Records @((Q 'aaa' 'npu' 16 -Ctx 7), (Q 'bbb' 'npu' 19 -Ctx 8)) -From aaa -To bbb)
    Check 'more checks passed is better' (((Part $c 'npu' 'short').Verdict -eq 'better') -and ((Part $c 'npu' 'longctx').Verdict -eq 'better'))
    $c = @(Compare-AtlasQuality -Records @((Q 'aaa' 'npu' 19), (Q 'bbb' 'npu' 20 -Set '2')) -From aaa -To bbb)
    Check 'a changed prompt set is not called a change' ((Part $c 'npu' 'short').Verdict -eq 'prompt set differs')
    $c = @(Compare-AtlasQuality -Records @((Q 'aaa' 'npu' 19), (Q 'bbb' 'npu' 5 -Ac $false), (Q 'bbb' 'npu' 4 -Valid $false)) -From aaa -To bbb)
    Check 'battery and invalid records are never used' ($c.Count -eq 0)
    $c = @(Compare-AtlasQuality -Records @((Q 'aaa' 'npu' 19), (Q 'bbb' 'npu' 5 -Ac $false)) -From aaa -To bbb -IncludeBattery)
    Check '-IncludeBattery admits a battery record' ((Part $c 'npu' 'short').Verdict -eq 'worse')
    $c = @(Compare-AtlasQuality -Records @((Q 'aaa' 'npu' 19), (Q 'bbb' 'npu' 19), (Q 'bbb' 'npu' 17)) -From aaa -To bbb)
    Check 'the latest record on a stack stands' ((Part $c 'npu' 'short').ToPassed -eq 17)
    $c = @(Compare-AtlasQuality -Records @((Q 'aaa' 'npu' 19), (Q 'bbb' 'npu' 19 -Model 'other')) -From aaa -To bbb)
    Check 'a model checked on one stack only is left out' ($c.Count -eq 0)

    Write-Host ''
    Write-Host 'Kept out of speed tables and the export' -ForegroundColor Cyan
    $bench = { param($stack, $decode) [pscustomobject]@{ kind = 'benchmark'; stateId = $stack; model = 'unsloth/Qwen3-4B-GGUF:Q4_0'; compute = 'npu'; promptTokens = 512; source = 'Invoke-BenchPrefill.ps1'
                                                       tokPerSec = $decode; prefillTps = $null; firstTokenS = $null; onAcPower = $true; valid = $true; ts = (Get-Date '2026-12-01').ToString('o') } }
    $rows = @(Compare-AtlasStacks -Records @((& $bench 'aaa' 30), (& $bench 'bbb' 30), (Q 'aaa' 'npu' 19), (Q 'bbb' 'npu' 5)) -From aaa -To bbb)
    Check 'a quality record adds no row to the speed comparison' (($rows.Count -eq 1) -and ($rows[0].Metric -eq 'decode'))
    $publishable = Test-AtlasPublishable ((Q 'aaa' 'npu' 19) | Add-Member -NotePropertyName source -NotePropertyValue 'Invoke-BenchQuality.ps1' -PassThru)
    Check 'the published export never takes a quality record' (-not $publishable)

    Write-Host ''
    Write-Host 'Compare-BenchStacks.ps1, over a temporary history' -ForegroundColor Cyan
    $state = [pscustomobject]@{ drivers = [pscustomobject]@{ adreno = 'x'; npu = 'y' }; geniex = [pscustomobject]@{ version = 'v1'; llamacpp = 'abc' }; foundry = '1'; packages = [pscustomobject]@{} }
    Remove-Item $tmp -Force -ErrorAction SilentlyContinue
    $all = @((& $bench 'aaaaaaaaaaaa' 30), (& $bench 'bbbbbbbbbbbb' 30), (Q 'aaaaaaaaaaaa' 'npu' 19), (Q 'bbbbbbbbbbbb' 'npu' 14), (Q 'aaaaaaaaaaaa' 'cpu' 18), (Q 'bbbbbbbbbbbb' 'cpu' 18)) |
        ForEach-Object { $_ | Add-Member -NotePropertyName state -NotePropertyValue $state -PassThru }
    $all | ForEach-Object { Add-Content $tmp ($_ | ConvertTo-Json -Compress -Depth 8) }
    $out = (& pwsh -NoProfile -File (Join-Path $PSScriptRoot 'Compare-BenchStacks.ps1') -From aaaa -To bbbb 2>&1 | Out-String)
    Check 'prints the quality table and calls out the result that got worse' (($out -match 'Output quality') -and ($out -match '19/22') -and ($out -match '14/22') -and ($out -match 'worse') -and ($out -match '1 quality result\(s\) got worse')) $out
}
finally { Remove-Item Env:ATLAS_HISTORY_PATH -ErrorAction SilentlyContinue; Remove-Item $tmp -Force -ErrorAction SilentlyContinue }

Write-Host ''
if ($fail) { Write-Host "$fail FAILED" -ForegroundColor Red } else { Write-Host 'all checks passed' -ForegroundColor Green }
exit $fail
