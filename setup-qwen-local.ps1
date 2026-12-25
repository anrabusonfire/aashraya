$ErrorActionPreference='Stop'
$qwenProjectRoot=$PSScriptRoot
Set-Location -LiteralPath $qwenProjectRoot
$qwenExecutable=Join-Path $qwenProjectRoot '.local\ollama\ollama.exe'
$qwenArchive=Join-Path $qwenProjectRoot '.local\ollama-runtime.zip'
$qwenTag='qwen3.5:4b'
if (-not (Test-Path -LiteralPath $qwenExecutable)) {
    New-Item -ItemType Directory -Path (Join-Path $qwenProjectRoot '.local') -Force | Out-Null
    & curl.exe --location --fail --retry 2 --silent --show-error --output $qwenArchive 'https://github.com/ollama/ollama/releases/download/v0.40.26/ollama-windows-amd64.zip'
    if ($LASTEXITCODE -ne 0) { throw 'Official Ollama runtime download failed.' }
    Expand-Archive -LiteralPath $qwenArchive -DestinationPath (Join-Path $qwenProjectRoot '.local\ollama') -Force
    $qwenSignature=Get-AuthenticodeSignature -LiteralPath $qwenExecutable
    if ($qwenSignature.Status -ne 'Valid') { throw 'Ollama executable signature could not be verified.' }
}
$env:OLLAMA_HOST='127.0.0.1:11434'
$env:OLLAMA_MODELS=Join-Path $qwenProjectRoot '.local\ollama-models'
$env:OLLAMA_NO_CLOUD='1'
$qwenUp=$false
try { $null=Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 2; $qwenUp=$true } catch {}
if (-not $qwenUp) {
    Start-Process -FilePath $qwenExecutable -ArgumentList @('serve') -WorkingDirectory $qwenProjectRoot -WindowStyle Hidden -RedirectStandardOutput "$qwenProjectRoot\.local\qwen-serve.stdout.log" -RedirectStandardError "$qwenProjectRoot\.local\qwen-serve.stderr.log"
    for ($qwenAttempt=0; $qwenAttempt -lt 30; $qwenAttempt++) {
        try { $null=Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 2; $qwenUp=$true; break } catch { Start-Sleep -Seconds 1 }
    }
}
if (-not $qwenUp) { throw 'Local Ollama did not start. Check .local/qwen-serve.stderr.log.' }
$qwenModels=Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 3
if (-not ($qwenModels.models | Where-Object { $_.name -eq $qwenTag })) {
    & $qwenExecutable pull $qwenTag
    if ($LASTEXITCODE -ne 0) { throw 'Qwen model download failed. Re-run this script to resume.' }
}
if (Test-Path -LiteralPath $qwenArchive) { Remove-Item -LiteralPath $qwenArchive }
Write-Host 'Local Qwen3.5:4b is ready. Start Aashraya normally; the model worker runs automatically.'
