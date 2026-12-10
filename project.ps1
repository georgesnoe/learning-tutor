param(
    [Parameter(Position = 0)]
    [ValidateSet(
        "--install", "--dev", "--backend-dev", "--frontend-dev",
        "--test", "--lint", "--format", "--format-check",
        "--check", "--build", "--help", "-h"
    )]
    [string]$Task = "--help"
)

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot

function Invoke-Native {
    param(
        [string]$Executable,
        [string[]]$Arguments,
        [string]$WorkingDirectory
    )

    Push-Location $WorkingDirectory
    try {
        & $Executable @Arguments
        if ($LASTEXITCODE -ne 0) {
            throw "$Executable failed with exit code $LASTEXITCODE."
        }
    }
    finally {
        Pop-Location
    }
}

function Show-Help {
    @"
Usage: .\project.ps1 <task>

Tasks:
  --install        Install backend and frontend dependencies
  --dev            Show the commands to start both development servers
  --backend-dev    Start the FastAPI development server
  --frontend-dev   Start the Vite development server
  --test           Run backend and frontend tests
  --lint           Run backend and frontend linters
  --format         Format backend and frontend code
  --format-check   Check formatting without changing files
  --check          Run lint, format checks, type checks, and tests
  --build          Build the frontend for production
  --help           Show this help
"@
}

try {
    switch ($Task) {
        { $_ -in "--help", "-h" } { Show-Help }
        "--install" {
            Invoke-Native "uv" @("sync") (Join-Path $Root "backend")
            Invoke-Native "npm" @("ci") (Join-Path $Root "frontend")
        }
        "--dev" {
            Write-Host "Start the backend and frontend in two separate terminals:"
            Write-Host "  .\project.ps1 --backend-dev"
            Write-Host "  .\project.ps1 --frontend-dev"
        }
        "--backend-dev" {
            Invoke-Native "uv" @("run", "--env-file", "../.env", "uvicorn", "app.main:app", "--reload", "--app-dir", "src") (Join-Path $Root "backend")
        }
        "--frontend-dev" {
            Invoke-Native "npm" @("run", "dev") (Join-Path $Root "frontend")
        }
        "--test" {
            Invoke-Native "uv" @("run", "pytest") (Join-Path $Root "backend")
            Invoke-Native "npm" @("test", "--", "--run") (Join-Path $Root "frontend")
        }
        "--lint" {
            Invoke-Native "uv" @("run", "ruff", "check", ".") (Join-Path $Root "backend")
            Invoke-Native "npm" @("run", "lint") (Join-Path $Root "frontend")
        }
        "--format" {
            Invoke-Native "uv" @("run", "ruff", "format", ".") (Join-Path $Root "backend")
            Invoke-Native "npm" @("run", "format") (Join-Path $Root "frontend")
        }
        "--format-check" {
            Invoke-Native "uv" @("run", "ruff", "format", "--check", ".") (Join-Path $Root "backend")
            Invoke-Native "npm" @("run", "format:check") (Join-Path $Root "frontend")
        }
        "--check" {
            Invoke-Native "uv" @("run", "ruff", "check", ".") (Join-Path $Root "backend")
            Invoke-Native "uv" @("run", "ruff", "format", "--check", ".") (Join-Path $Root "backend")
            Invoke-Native "uv" @("run", "pytest") (Join-Path $Root "backend")
            Invoke-Native "npm" @("run", "lint") (Join-Path $Root "frontend")
            Invoke-Native "npm" @("run", "format:check") (Join-Path $Root "frontend")
            Invoke-Native "npm" @("run", "typecheck") (Join-Path $Root "frontend")
            Invoke-Native "npm" @("test", "--", "--run") (Join-Path $Root "frontend")
        }
        "--build" {
            Invoke-Native "npm" @("run", "build") (Join-Path $Root "frontend")
        }
    }
    exit 0
}
catch {
    Write-Error $_
    exit 1
}
