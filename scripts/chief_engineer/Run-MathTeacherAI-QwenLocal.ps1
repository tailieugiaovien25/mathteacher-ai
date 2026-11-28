[CmdletBinding()]
param(
    [ValidateRange(1, 65535)]
    [int]$Port = 8501,
    [string]$Model = "qwen3:0.6b",
    [string]$OllamaBaseUrl = "http://127.0.0.1:11434"
)

$ErrorActionPreference = "Stop"
$repoRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot "..\.."))
$entryPoint = Join-Path $repoRoot "streamlit_app.py"
$secretsPath = Join-Path $repoRoot ".streamlit\secrets.toml"
if (-not (Test-Path -LiteralPath $entryPoint -PathType Leaf)) {
    throw "MathTeacher AI portal entry point was not found: $entryPoint"
}

$hasSupabaseEnvironment = -not [string]::IsNullOrWhiteSpace($env:SUPABASE_URL) -and
    -not [string]::IsNullOrWhiteSpace($env:SUPABASE_PUBLISHABLE_KEY)
if (-not (Test-Path -LiteralPath $secretsPath -PathType Leaf) -and -not $hasSupabaseEnvironment) {
    throw "Configure Supabase login in .streamlit\secrets.toml or SUPABASE_URL / SUPABASE_PUBLISHABLE_KEY before launching the integrated portal. This launcher does not bypass portal authentication."
}

$normalizedBaseUrl = $OllamaBaseUrl.TrimEnd('/')
try {
    $tags = Invoke-RestMethod -Uri "$normalizedBaseUrl/api/tags" -TimeoutSec 5
}
catch {
    throw "Cannot reach Ollama at $normalizedBaseUrl. Start Ollama and try again."
}
$installedModels = @($tags.models | ForEach-Object { [string]$_.name })
if ($installedModels -notcontains $Model) {
    throw "Ollama model '$Model' is not installed. Run: ollama pull $Model"
}

$python = Join-Path $repoRoot ".venv\Scripts\python.exe"
$streamlitCommand = $null
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    $streamlitCommand = Get-Command streamlit -ErrorAction SilentlyContinue
    if (-not $streamlitCommand) {
        throw "Install Streamlit in the project .venv or make the streamlit command available on PATH."
    }
}

$environmentNames = @(
    "SYSTEM_ADMIN_AI_ENABLED",
    "MATH_TEACHER_AI_PROVIDER",
    "MATH_TEACHER_AI_MODEL",
    "OLLAMA_BASE_URL",
    "MATH_TEACHER_AI_RUNTIME_CONFIG_AUTHORITATIVE",
    "PYTHONPATH"
)
$oldEnvironment = @{}
foreach ($name in $environmentNames) { $oldEnvironment[$name] = [Environment]::GetEnvironmentVariable($name, "Process") }

try {
    $env:SYSTEM_ADMIN_AI_ENABLED = "true"
    $env:MATH_TEACHER_AI_PROVIDER = "ollama"
    $env:MATH_TEACHER_AI_MODEL = $Model
    $env:OLLAMA_BASE_URL = $normalizedBaseUrl
    $env:MATH_TEACHER_AI_RUNTIME_CONFIG_AUTHORITATIVE = "1"
    $env:PYTHONPATH = Join-Path $repoRoot "src"
    Push-Location $repoRoot
    Write-Host "Launching the authenticated MathTeacher AI portal with Ollama $Model."
    Write-Host "Sign in with an ADMIN account, then open ADMIN > AI Agent."
    if (Test-Path -LiteralPath $python -PathType Leaf) {
        & $python -m streamlit run $entryPoint --server.address 127.0.0.1 --server.port $Port
    }
    else {
        & $streamlitCommand.Source run $entryPoint --server.address 127.0.0.1 --server.port $Port
    }
    exit $LASTEXITCODE
}
finally {
    Pop-Location -ErrorAction SilentlyContinue
    foreach ($name in $environmentNames) {
        [Environment]::SetEnvironmentVariable($name, $oldEnvironment[$name], "Process")
    }
}
