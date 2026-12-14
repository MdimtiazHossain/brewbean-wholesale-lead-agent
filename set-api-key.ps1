# Saves your Claude API key for this Windows user (only on this PC).
# The key is typed into this window only; it is not shown on screen or sent anywhere else.
$secure = Read-Host "Paste your Claude API key (it starts with sk-ant-) and press Enter" -AsSecureString
$key = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
if (-not $key.StartsWith("sk-ant-")) { Write-Host "That doesn't look like a Claude API key. Nothing was saved." -ForegroundColor Red; exit 1 }
[Environment]::SetEnvironmentVariable("ANTHROPIC_API_KEY", $key, "User")
Write-Host "Saved. You can close this window and tell Claude 'done'." -ForegroundColor Green
