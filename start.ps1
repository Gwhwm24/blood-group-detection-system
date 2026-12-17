[CmdletBinding()]
param(
    [Alias("RecreateEnvironment")]
    [switch]$ResetEnvironment
)

# One-command Windows launcher for the offline Blood Group Detection System.
$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$VenvPath = Join-Path $ProjectRoot ".venv"
$VenvPython = Join-Path $VenvPath "Scripts\python.exe"
$VersionProbe = "import sys; raise SystemExit(0 if (3, 11) <= sys.version_info[:2] <= (3, 13) else 1)"

Set-Location -LiteralPath $ProjectRoot

function Find-SupportedPython {
    $pyLauncher = Get-Command py -ErrorAction SilentlyContinue
    if ($pyLauncher) {
        foreach ($version in "3.13", "3.12", "3.11") {
            & py "-$version" -c $VersionProbe 2>$null
            if ($LASTEXITCODE -eq 0) {
                return ((& py "-$version" -c "import sys; print(sys.executable)" 2>$null |
                    Select-Object -First 1).Trim())
            }
        }
    }

    foreach ($commandName in "python3.13", "python3.12", "python3.11", "python") {
        $command = Get-Command $commandName -ErrorAction SilentlyContinue
        if (-not $command) {
            continue
        }
        & $command.Source -c $VersionProbe 2>$null
        if ($LASTEXITCODE -eq 0) {
            return $command.Source
        }
    }

    throw @"
Python 3.11, 3.12, or 3.13 is required. Python 3.15 is not yet supported by
this project's Pillow/OpenCV image stack. Install Python 3.13, close and reopen
PowerShell, then launch this script again.
"@
}

if (Test-Path -LiteralPath $VenvPython) {
    & $VenvPython -c $VersionProbe 2>$null
    if ($LASTEXITCODE -ne 0) {
        if (-not $ResetEnvironment) {
            throw @"
The existing .venv uses an unsupported Python version. Run this once to replace it:
  powershell -ExecutionPolicy Bypass -File .\start.ps1 -RecreateEnvironment
"@
        }
        $resolvedVenv = (Resolve-Path -LiteralPath $VenvPath).Path
        if (-not $resolvedVenv.StartsWith($ProjectRoot + "\", [System.StringComparison]::OrdinalIgnoreCase)) {
            throw "Refusing to remove a virtual environment outside the project folder."
        }
        Remove-Item -LiteralPath $resolvedVenv -Recurse -Force
    }
}

if (-not (Test-Path -LiteralPath $VenvPython)) {
    $Python = Find-SupportedPython
    Write-Host "Creating a Python virtual environment with $Python..."
    & $Python -m venv $VenvPath
}

Write-Host "Checking and installing project dependencies..."
& $VenvPython -m pip install --upgrade pip
& $VenvPython -m pip install -r (Join-Path $ProjectRoot "requirements.txt")

Write-Host "Starting the local dashboard at http://127.0.0.1:8501"
& $VenvPython -m streamlit run (Join-Path $ProjectRoot "src\app.py") --server.address 127.0.0.1
