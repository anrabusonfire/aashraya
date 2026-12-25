$ErrorActionPreference = 'Stop'
$taskRoot = $PSScriptRoot
Set-Location -LiteralPath $taskRoot
if (-not (Test-Path -LiteralPath '.local\postgres\pgsql\bin\postgres.exe')) {
    throw 'Portable PostgreSQL is not present. Follow README.md for a fresh Docker/native setup.'
}
function Test-LocalPort([int]$Port) {
    $client = [System.Net.Sockets.TcpClient]::new()
    try {
        $pending = $client.ConnectAsync('127.0.0.1', $Port)
        return $pending.Wait(800) -and $client.Connected
    } catch { return $false } finally { $client.Dispose() }
}
if (-not (Test-LocalPort 55432)) {
    Start-Process -FilePath "$taskRoot\.local\postgres\pgsql\bin\postgres.exe" -ArgumentList @('-D', '.local/pgdata', '-p', '55432', '-h', '127.0.0.1', '-c', 'shared_buffers=32MB', '-c', 'max_connections=40') -WorkingDirectory $taskRoot -WindowStyle Hidden -RedirectStandardOutput "$taskRoot\.local\postgres-start.stdout.log" -RedirectStandardError "$taskRoot\.local\postgres-start.stderr.log"
    for ($attempt = 0; $attempt -lt 20; $attempt++) {
        if (Test-LocalPort 55432) { break }
        Start-Sleep -Milliseconds 500
    }
}
$env:DJANGO_DEBUG = 'true'
$env:DEMO_MODE = 'false'
$env:DATABASE_URL = 'postgresql://aashraya:local_dev_password@127.0.0.1:55432/aashraya'
if ([string]::IsNullOrWhiteSpace($env:SCRAPER_ENABLED)) { $env:SCRAPER_ENABLED = 'true' }
if ([string]::IsNullOrWhiteSpace($env:SCRAPER_AUTOSTART)) { $env:SCRAPER_AUTOSTART = 'true' }
$env:SCRAPER_PARSER_MODE = 'ipc'
$env:SCRAPER_PARSER_ISOLATION = 'local'
$env:SCRAPER_ARCHIVE_ROOT = "$taskRoot\.local\scraper-archive"
$env:SCRAPER_IPC_ROOT = "$taskRoot\.local\scraper-ipc"
if (Test-Path -LiteralPath "$taskRoot\.local\tesseract\tesseract.exe") {
    $env:TESSERACT_CMD = "$taskRoot\.local\tesseract\tesseract.exe"
    $env:TESSDATA_PREFIX = "$taskRoot\.local\tesseract\tessdata"
}
& "$taskRoot\.venv\Scripts\python.exe" backend/manage.py migrate --noinput
if ($LASTEXITCODE -ne 0) { throw 'Database migration failed; application services were not started.' }
if (-not (Test-LocalPort 8000)) {
    Start-Process -FilePath "$taskRoot\.venv\Scripts\python.exe" -ArgumentList @('backend/manage.py', 'runserver', '127.0.0.1:8000') -WorkingDirectory $taskRoot -WindowStyle Hidden -RedirectStandardOutput "$taskRoot\.local\api.stdout.log" -RedirectStandardError "$taskRoot\.local\api.stderr.log"
}
else {
    Write-Host 'Backend is already running. Restart it to load code changes and scraper autostart.'
}
if (-not (Test-LocalPort 5173)) {
    Start-Process -FilePath (Get-Command npm.cmd).Source -ArgumentList @('run', 'dev', '--', '--port', '5173', '--strictPort') -WorkingDirectory "$taskRoot\frontend" -WindowStyle Hidden -RedirectStandardOutput "$taskRoot\.local\web.stdout.log" -RedirectStandardError "$taskRoot\.local\web.stderr.log"
}
Write-Host 'Aashraya is starting at http://127.0.0.1:5173. Create an account and choose your address.'
Write-Host 'Staff administration: http://127.0.0.1:8000/admin/ (create your own superuser first; see docs/admin-guide.md).'
Write-Host 'Logs are in .local. See README.md for foreground commands and setup details.'
Write-Host 'The backend starts website intake, fetch/extraction workers and the parser. New websites are ingested once; timed crawling is disabled.'
