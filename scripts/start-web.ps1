param(
    [string]$PythonPath = "",
    [int]$Port = 8010,
    [switch]$Lan
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $ProjectRoot

function Test-Python311 {
    param(
        [string]$Command,
        [string[]]$PrefixArgs = @()
    )
    if ([string]::IsNullOrWhiteSpace($Command)) { return $false }

    $resolved = $Command
    if ($Command.Contains("\") -or $Command.Contains("/") -or [System.IO.Path]::IsPathRooted($Command)) {
        $candidate = if ([System.IO.Path]::IsPathRooted($Command)) {
            $Command
        } else {
            Join-Path $ProjectRoot $Command
        }
        if (-not (Test-Path -LiteralPath $candidate -PathType Leaf)) { return $false }
        $resolved = (Resolve-Path -LiteralPath $candidate).Path
    } else {
        $found = Get-Command $resolved -ErrorAction SilentlyContinue
        if (-not $found) { return $false }
    }

    try {
        $checkArgs = @()
        if ($PrefixArgs.Count -gt 0) { $checkArgs += $PrefixArgs }
        $checkArgs += @("-c", "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)")
        & $resolved @checkArgs *> $null
        return ($LASTEXITCODE -eq 0)
    } catch {
        return $false
    }
}

$selectedCommand = $null
$selectedPrefix = @()
$selectedLabel = ""

if (-not [string]::IsNullOrWhiteSpace($PythonPath)) {
    if (-not (Test-Python311 -Command $PythonPath)) {
        Write-Error "Specified -PythonPath is not a usable Python >= 3.11 interpreter: $PythonPath"
        exit 1
    }
    $selectedCommand = $PythonPath
    $selectedLabel = "PythonPath"
} else {
    $candidates = @(
        @{ Label = ".venv"; Command = (Join-Path (Join-Path (Join-Path $ProjectRoot ".venv") "Scripts") "python.exe"); Prefix = @() }
    )
    if (-not [string]::IsNullOrWhiteSpace($env:VIRTUAL_ENV)) {
        $candidates += @{ Label = "VIRTUAL_ENV"; Command = (Join-Path (Join-Path $env:VIRTUAL_ENV "Scripts") "python.exe"); Prefix = @() }
    }
    $candidates += @{ Label = "py -3"; Command = "py"; Prefix = @("-3") }
    $candidates += @{ Label = "python3"; Command = "python3"; Prefix = @() }
    $candidates += @{ Label = "python"; Command = "python"; Prefix = @() }

    foreach ($candidate in $candidates) {
        if (Test-Python311 -Command $candidate.Command -PrefixArgs $candidate.Prefix) {
            $selectedCommand = $candidate.Command
            $selectedPrefix = $candidate.Prefix
            $selectedLabel = $candidate.Label
            break
        }
    }
}

if ($null -eq $selectedCommand) {
    Write-Error "No usable Python >= 3.11 found. Checked: .venv, VIRTUAL_ENV, py -3, python3, python."
    exit 1
}

Write-Host "Using Python ($selectedLabel): $selectedCommand $($selectedPrefix -join ' ')"
$runPy = Join-Path $ProjectRoot "run.py"
$serveArgs = @($runPy, "serve", "--port", "$Port")
if ($Lan) { $serveArgs += "--lan" }
& $selectedCommand @selectedPrefix @serveArgs
exit $LASTEXITCODE
