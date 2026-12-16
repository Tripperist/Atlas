<#
.SYNOPSIS
    History records and report rows for the output-quality check (evals/npu-quality).

.DESCRIPTION
    Speed records say how fast a model answers; these say whether the answers are still right. One record of
    kind `quality` is written per model and compute variant:

      * `quality.short` and `quality.longctx`: checks passed and the total, per category for the short part;
      * how many answers were identical to the CPU's (the reference), and which prompts the variant got right
        or wrong against it;
      * `quality.promptSet`, the version of the fixed prompt set: counts are comparable only when it is equal.

    A quality record carries no tokPerSec, prefillTps or firstTokenS, so it can never reach a throughput table,
    a stack comparison of speeds or the published export (which takes benchmark and control records only).
    A run with a crashed or unparseable generation is written valid = false, with the reason.

    Pure functions over summary and record objects, so they can be tested without a history file or a model.
#>
#requires -Version 7

function Add-AtlasQualityRecords {
    <#
    .SYNOPSIS
        Write one quality record per model and variant from a `quality.py summarize --json` summary.
    #>
    [CmdletBinding()]
    param(
        [Parameter(Mandatory)]$State,
        [Parameter(Mandatory)]$Summary,
        [string]$HarnessVersion,
        [int]$Seed = 1,
        [string]$ResultsPath
    )
    $problem = @()
    if ($Summary.nonzeroExit) { $problem += "$($Summary.nonzeroExit) generation(s) exited non-zero" }
    if ($Summary.unparsed) { $problem += "$($Summary.unparsed) generation(s) printed no stats line" }
    if ($Summary.empty) { $problem += "$($Summary.empty) empty answer(s)" }

    foreach ($m in $Summary.models.PSObject.Properties) {
        $name = if ($Summary.modelNames.PSObject.Properties[$m.Name]) { $Summary.modelNames.($m.Name) } else { $m.Name }
        foreach ($v in $m.Value.PSObject.Properties) {
            $e = $v.Value
            $n = 0
            foreach ($part in $e.parts.PSObject.Properties) { $n += [int]$part.Value.total }
            $quality = [ordered]@{ promptSet = [string]$Summary.promptSet; parts = $e.parts; decodeTokS = $e.decodeTokS }
            if ($e.PSObject.Properties['repeatIdentical']) { $quality['repeatIdentical'] = $e.repeatIdentical }
            $extra = @{ quality = $quality }
            if ($ResultsPath) { $extra['qualityResults'] = $ResultsPath }
            if ($problem) { $extra['valid'] = $false; $extra['validReason'] = ($problem -join '; ') }
            $null = Add-AtlasBenchmarkRecord -State $State -Source 'Invoke-BenchQuality.ps1' -Model $name -Compute $v.Name `
                -Kind quality -Harness 'geniex infer' -HarnessVersion $HarnessVersion -N $n -Seed $Seed -Extra $extra
        }
    }
}

function Get-AtlasQualityRows {
    <#
    .SYNOPSIS
        Display rows for quality records: what each variant passed, and how close it is to the CPU.
    #>
    [CmdletBinding()]
    param([Parameter(Mandatory)][AllowEmptyCollection()][object[]]$Records)
    foreach ($r in @($Records | Where-Object { $_.kind -eq 'quality' -and $_.quality } | Sort-Object model, compute)) {
        $p = $r.quality.parts
        $frac = { param($x) if ($x) { '{0}/{1}' -f $x.passed, $x.total } else { '' } }
        $tool = if ($p.short -and $p.short.byCategory.tool) { '{0}/{1}' -f $p.short.byCategory.tool[0], $p.short.byCategory.tool[1] } else { '' }
        $same = foreach ($k in 'short', 'longctx') {
            if ($p.$k -and $p.$k.PSObject.Properties['identicalToReference']) { '{0}/{1}' -f $p.$k.identicalToReference, $p.$k.comparedToReference }
        }
        [pscustomobject]@{
            Model = $r.model; Variant = $r.compute; Short = (& $frac $p.short); Tools = $tool; LongContext = (& $frac $p.longctx)
            SameAsCpu = (@($same) -join ' and '); Decode = $r.quality.decodeTokS; Valid = ($r.valid -ne $false)
        }
    }
}

function Compare-AtlasQuality {
    <#
    .SYNOPSIS
        Checks passed on two stacks, for the models and variants both have quality records for.
    .DESCRIPTION
        One record stands for a model and variant on a stack: AC power over unknown over battery (battery only with
        -IncludeBattery), then the latest. Invalid records never count. If the prompt sets differ the counts are not
        comparable, and the verdict says so instead of calling a change.
    #>
    [CmdletBinding()]
    param(
        [Parameter(Mandatory)][object[]]$Records,
        [Parameter(Mandatory)][string]$From,
        [Parameter(Mandatory)][string]$To,
        [switch]$IncludeBattery
    )
    $q = @($Records | Where-Object { $_.kind -eq 'quality' -and $_.valid -ne $false -and $_.quality })
    $tier = { param($r) if ($r.onAcPower -eq $true) { 0 } elseif ($null -eq $r.onAcPower) { 1 } else { 2 } }
    $pick = {
        param($stack, $model, $compute)
        $c = @($q | Where-Object { $_.stateId -like "$stack*" -and $_.model -eq $model -and $_.compute -eq $compute -and ($IncludeBattery -or $_.onAcPower -ne $false) })
        $c | Sort-Object @{ Expression = { & $tier $_ } }, @{ Expression = { [datetime]$_.ts }; Descending = $true } | Select-Object -First 1
    }
    $cells = @($q | Where-Object { $_.stateId -like "$From*" -or $_.stateId -like "$To*" } | ForEach-Object { [pscustomobject]@{ Model = $_.model; Compute = $_.compute } } |
               Sort-Object Model, Compute -Unique)
    foreach ($c in $cells) {
        $a = & $pick $From $c.Model $c.Compute
        $b = & $pick $To $c.Model $c.Compute
        if (-not $a -or -not $b) { continue }
        foreach ($part in 'short', 'longctx') {
            $pa = $a.quality.parts.$part; $pb = $b.quality.parts.$part
            if (-not $pa -or -not $pb) { continue }
            $verdict = if ([string]$a.quality.promptSet -ne [string]$b.quality.promptSet -or $pa.total -ne $pb.total) { 'prompt set differs' }
                       elseif ($pb.passed -gt $pa.passed) { 'better' } elseif ($pb.passed -lt $pa.passed) { 'worse' } else { 'same' }
            [pscustomobject]@{
                Model = $c.Model; Compute = $c.Compute; Part = $part
                FromPassed = [int]$pa.passed; FromTotal = [int]$pa.total; ToPassed = [int]$pb.passed; ToTotal = [int]$pb.total
                ToSameAsReference = $(if ($pb.PSObject.Properties['identicalToReference']) { '{0}/{1}' -f $pb.identicalToReference, $pb.comparedToReference } else { '' })
                Verdict = $verdict
            }
        }
    }
}

Export-ModuleMember -Function Add-AtlasQualityRecords, Get-AtlasQualityRows, Compare-AtlasQuality
