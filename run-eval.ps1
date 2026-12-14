param([int]$Limit = 0, [string]$Model = "claude-haiku-5-5")
$env:ANTHROPIC_API_KEY = [Environment]::GetEnvironmentVariable("ANTHROPIC_API_KEY", "User")
$env:BREWBEAN_MODEL = $Model
$env:PYTHONIOENCODING = "utf-8"
Set-Location $PSScriptRoot
.\.venv\Scripts\python.exe eval\run_eval.py --limit $Limit 2>&1 | Tee-Object -FilePath "eval\last-run.txt"
