$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$python = Join-Path $backend '.venv\Scripts\python.exe'
$logs = Join-Path $env:LOCALAPPDATA 'WisdomAI\logs'
$children = @()
$client = $null

function Find-WisdomPython {
    $candidates = @()
    foreach ($name in 'python.exe','py.exe') {
        $command = Get-Command $name -ErrorAction SilentlyContinue
        if ($command -and $command.Source -notmatch '\\WindowsApps\\') {
            $candidates += $command.Source
        }
    }
    $uvRoot = Join-Path $env:APPDATA 'uv\python'
    if (Test-Path $uvRoot) {
        $candidates += @(Get-ChildItem -Path "$uvRoot\cpython-3.*\python.exe" -File -ErrorAction SilentlyContinue |
            Sort-Object FullName -Descending | ForEach-Object { $_.FullName })
    }
    foreach ($candidate in $candidates) {
        try {
            & $candidate -c "import sys; sys.exit(0 if sys.version_info >= (3,12) else 1)" 2>$null
            if ($LASTEXITCODE -eq 0) { return $candidate }
        } catch { }
    }
    throw 'Install Python 3.12 or newer from python.org, then try again.'
}

function Stop-WisdomChild($child) {
    if ($null -ne $child) {
        try {
            $child.Refresh()
            if (-not $child.HasExited) {
                & "$env:SystemRoot\System32\taskkill.exe" /PID $child.Id /T /F 2>$null | Out-Null
            }
        } catch { }
    }
}

function Test-WisdomService([int]$port, [string]$kind) {
    $listeners = @(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)
    if ($listeners.Count -eq 0) {
        $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $port)
        try { $listener.Start(); return $false }
        catch { throw "Port $port is unavailable. Check the application using it." }
        finally { $listener.Stop() }
    }
    $owner = Get-CimInstance Win32_Process -Filter "ProcessId=$($listeners[0].OwningProcess)"
    $identity = "$($owner.ExecutablePath) $($owner.CommandLine)"
    if ($kind -eq 'api') {
        if ($identity.IndexOf($backend, [StringComparison]::OrdinalIgnoreCase) -lt 0 -or
            $identity -notmatch 'uvicorn') {
            throw "Port $port belongs to another application. It was left running."
        }
    } else {
        if ($owner.Name -ne 'node.exe') {
            throw "Port $port belongs to another application. It was left running."
        }
    }
    Add-Type -AssemblyName System.Net.Http
    $handler = [System.Net.Http.HttpClientHandler]::new()
    $handler.UseProxy = $false
    $probe = [System.Net.Http.HttpClient]::new($handler)
    $probe.Timeout = [TimeSpan]::FromSeconds(10)
    try {
        if ($kind -eq 'api') {
            $body = $probe.GetStringAsync("http://127.0.0.1:$port/health").GetAwaiter().GetResult()
            if ($body -notmatch '"status"\s*:\s*"ok"') { throw 'Unexpected API response' }
            $search = $probe.GetStringAsync("http://127.0.0.1:$port/web-search/status").GetAwaiter().GetResult()
            if ($search -notmatch '"configured"\s*:\s*true') { throw 'Web search API is unavailable' }
        } else {
            $body = $probe.GetStringAsync("http://127.0.0.1:$port").GetAwaiter().GetResult()
            if ($body -notmatch 'THOUGHTFUL LIVING|INSIGHT WORKSPACE') { throw 'Unexpected interface response' }
        }
    } catch { throw "Port $port is occupied by an older or unverified service. Stop the previous Wisdom AI launcher and start it again. The service was left running." }
    finally { $probe.Dispose() }
    return $true
}

try {
    Write-Host 'Wisdom AI launcher' -ForegroundColor Green
    if (!(Test-Path (Join-Path $backend 'app\main.py')) -or !(Test-Path (Join-Path $frontend 'package.json'))) {
        throw 'Wisdom AI project files were not found.'
    }
    $npm = Get-Command npm.cmd -ErrorAction Stop
    $apiRunning = Test-WisdomService 8001 'api'
    $webRunning = Test-WisdomService 3001 'web'
    if (!(Test-Path $python)) {
        Write-Host 'First-time setup: creating the Python environment. Internet access is required.'
        $basePython = Find-WisdomPython
        & $basePython -m venv (Join-Path $backend '.venv')
        if ($LASTEXITCODE -ne 0) { throw 'Python environment setup failed.' }
    }
    & $python -c "import importlib.util,sys; sys.exit(0 if all(importlib.util.find_spec(x) for x in ('fastapi','uvicorn','httpx','dotenv')) else 1)"
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'Installing Python components. Please wait.'
        & $python -m pip install -r (Join-Path $backend 'requirements.txt')
        if ($LASTEXITCODE -ne 0) { throw 'Python component installation failed.' }
    }
    if (!(Test-Path (Join-Path $frontend 'node_modules\next\package.json'))) {
        Write-Host 'Installing interface components. Please wait.'
        Push-Location $frontend
        try {
            & $npm.Source ci
            if ($LASTEXITCODE -ne 0) { throw 'Interface component installation failed.' }
        } finally { Pop-Location }
    }
    New-Item -ItemType Directory -Force -Path $logs | Out-Null
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
    Write-Host 'Starting Wisdom AI...'
    if (!$apiRunning) {
        $api = Start-Process -FilePath $python -ArgumentList '-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8001' -WorkingDirectory $backend -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logs "$stamp-api.out.log") -RedirectStandardError (Join-Path $logs "$stamp-api.err.log") -PassThru
        $children += $api
    }
    if (!$webRunning) {
        $env:NEXT_PUBLIC_API_URL = 'http://127.0.0.1:8001'
        $web = Start-Process -FilePath $env:ComSpec -ArgumentList '/d','/c','npm.cmd run dev -- --port 3001' -WorkingDirectory $frontend -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logs "$stamp-web.out.log") -RedirectStandardError (Join-Path $logs "$stamp-web.err.log") -PassThru
        $children += $web
    }
    Add-Type -AssemblyName System.Net.Http
    $handler = [System.Net.Http.HttpClientHandler]::new()
    $handler.UseProxy = $false
    $client = [System.Net.Http.HttpClient]::new($handler)
    $client.Timeout = [TimeSpan]::FromSeconds(5)
    $deadline = (Get-Date).AddMinutes(3)
    $ready = $false
    while ((Get-Date) -lt $deadline) {
        foreach ($child in $children) { $child.Refresh(); if ($child.HasExited) { throw 'A service stopped during startup. Check the log folder below.' } }
        try {
            $health = $client.GetStringAsync('http://127.0.0.1:8001/health').GetAwaiter().GetResult()
            $page = $client.GetAsync('http://127.0.0.1:3001').GetAwaiter().GetResult()
            if ($health -match '"status"\s*:\s*"ok"' -and $page.IsSuccessStatusCode) {
                $ready = $true
                break
            }
        } catch { }
        Start-Sleep -Seconds 2
    }
    if (!$ready) { throw 'Startup timed out. Check the log folder below.' }
    Start-Process 'http://127.0.0.1:3001'
    Write-Host 'Wisdom AI is running. Keep this window open.' -ForegroundColor Green
    Write-Host 'To stop Wisdom AI, press Enter in this window.'
    if ($children.Count -gt 0) { [void](Read-Host) }
} catch {
    Write-Host ($_ | Out-String) -ForegroundColor Red
    Write-Host "Logs: $logs"
    [void](Read-Host 'Press Enter to close')
} finally {
    foreach ($child in $children) { Stop-WisdomChild $child }
    if ($null -ne $client) { $client.Dispose() }
}
