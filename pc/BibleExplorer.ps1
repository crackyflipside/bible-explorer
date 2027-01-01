# Bible Explorer launcher for Windows. Local-only: binds 127.0.0.1:8796, no service, task, firewall rule or startup entry.
#   powershell -ExecutionPolicy Bypass -File BibleExplorer.ps1 start [-NoBrowser]   install a waiting signed update (if any), start the server, open the browser chosen in config\launcher.json (default browser, or an open-source browser: ungoogled-chromium or Firefox)
#   powershell -ExecutionPolicy Bypass -File BibleExplorer.ps1 stop                  stop the server: ONLY the pid in run\server.pid, and only if that
#                                                                                    pid is still this app's python running BibleExplorer\app\server.py
#   powershell -ExecutionPolicy Bypass -File BibleExplorer.ps1 status
#   powershell -ExecutionPolicy Bypass -File BibleExplorer.ps1 update [-Root DIR] [-NoServer]   only check/install a waiting update (used by the box test)
# Never finds or stops a process by name or pattern. Finds Python 3.11+ at run time (see Find-Python) and uses the existing Ollama (127.0.0.1:11434).
# Portable: every path is relative to this file's folder ($PSScriptRoot) or the app root, so the app can live in any folder, e.g. <install drive>\Bible Explorer.
#
# SIGNED UPDATES (one zip: updates\Bible-Explorer-update.zip). Built only by tools/pack-pc-update.sh on the Bible Explorer box with the private key.
# Before touching anything the launcher checks, with built-in .NET crypto only (no modules):
#   1. manifest.sig is a valid RSA-3072 / SHA-256 / PKCS#1 v1.5 signature of manifest.json by the PINNED public key below;
#   2. every file's sha256 and size match the manifest; 3. no unlisted file, no '..', absolute, drive or UNC path, no protected (user-data) path;
#   4. the version is newer than VERSION.json (no downgrade or replay); 5. an included launcher carries the same pinned key (a key change needs a manual reinstall).
# Any failure: nothing is installed, the zip moves to updates\rejected\, the reason goes to logs\update.log and logs\update-status.json (shown in the app).
# Success path: backup to backups\<date> (app\, pc\, every file to be replaced or retired, user data such as data-private\conversations.sqlite;
# the last 3 backups are kept), install from a verified staging copy, roll back from the backup on any error, delete the zip, record VERSION.json.
# User data (data-private\conversations.sqlite and the other protected paths) is never written or deleted by an update, only backed up.
#   -Python PATH   use this python.exe (checked: must be 3.11 or newer); also read from the environment variable BIBLE_PYTHON. Used by Bible Explorer.exe
#                  (portable launcher) to pass in the bundled or same-drive Python. Takes priority over the search in Find-Python.
#   -WaitPid N     wait (up to 60 s) for process N to exit before doing anything: Bible Explorer.exe uses it so the updater can replace the exe.
#   -Browser X     BE-19: browser chosen by Bible Explorer.exe: a path to chrome.exe/firefox.exe, or 'default'. Without it this script searches itself (Find-Browser).
#   Portable: the app folder can be on any drive (<install drive>\Bible Explorer). Everything this script writes is under that folder: run\, logs\, updates\,
#   backups\, tmp\ (TEMP of the server process) and browser-profile-chromium\ (Chromium profile) and browser-profile-firefox\ (Firefox profile).
param([ValidateSet('start','stop','status','update')][string]$Cmd = 'start', [switch]$NoBrowser, [string]$Root = '', [switch]$NoServer, [string]$Python = '', [int]$WaitPid = 0, [string]$Browser = '')
$ErrorActionPreference = 'Stop'
if (-not $Root) { $Root = Split-Path -Parent $PSScriptRoot }          # ...\BibleExplorer  (this file lives in ...\BibleExplorer\pc)
function N([string]$rel) { return ($rel -replace '[\\/]', [IO.Path]::DirectorySeparatorChar) }   # install-relative path -> native separators
$PythonHint = if ($Python) { $Python } else { $env:BIBLE_PYTHON }   # BE-18: a python.exe handed in by Bible Explorer.exe (or BIBLE_PYTHON); tried first
$Python = $null   # BE-17: found at run time by Find-Python (only when the server is started)
$Server = Join-Path $Root (N 'app/server.py')
$Run    = Join-Path $Root 'run'; $PidFile = Join-Path $Run 'server.pid'
$Logs   = Join-Path $Root 'logs'
# Port from app\config.json (default 8796), the same file the app server reads.
$Port = 8796
try { $cfgPort = [int]((Get-Content -LiteralPath (Join-Path $Root (N 'app/config.json')) -Raw | ConvertFrom-Json).port); if ($cfgPort -ge 1 -and $cfgPort -le 65535) { $Port = $cfgPort } } catch { }
$Url    = "http://127.0.0.1:$Port"

# ---- pinned update-signing public key (RSA-3072). Changing it requires a manual reinstall of this launcher, never an update.
$PinnedKeyModulus  = 'qztPIsOQR3MHwUo9DutOUXJwvw778Th20f45WWOlkr+4PcidvNcmyo4ZIF8iUFwFrQ5MGwVUO3lfT3Mo97I3i04YfDI5CBKL8uwvCa/IhIDP9Ao6t9gJ6s2Swm9pOKi7iZB023ogIe8+Xti2pIS5Z4GuVee5GZ0bVwfvjJtC9LXSGzC167T5pHQ7u5oecxSV6RYCWwGlSGZw9IW3juA2o2mbBC3HoLT4k6QXFMstZy9ueVME6mtFqkqVAwUlRRR7esNw9eo0Du1W1/0umOZtvmNqMg8Uo0ctaoVlF8nTTXdxQJQq70xh6BywZHlZ1qVWgLQIo4sr3bRcQz2trz2/0nb8SwdoKZqvcdHGmEddYNyR4EuYVjDQQorEwJK/Fz7wdyMDQCEV0zbZsLhTzd4HrOLPDP+k+4F+5/oKGSaPJm0y1EF8EBUbEqeOPs+mBACapsJ8zvC+ZyiLjIydoUwrfvT78AZyBwhsqO7QTD8tmtbc5zOsFoc/+hRpIWlf2akF'
$PinnedKeyExponent = 'AQAB'
$PinnedKeyId       = 'a7b73ccad15c529ccb5ca66b416492e7a5407ee88c9d50b18a816e37b3fe0053'
$Protected = @('data-private/conversations.sqlite', 'data-private/conversations.sqlite-journal', 'data-private/conversations.sqlite-wal', 'data-private/esv-cache.sqlite', 'data-private/tile-cache.sqlite', 'data-private/tile-cache.sqlite-journal', 'data-private/tile-cache.sqlite-wal', 'data-private/wiki-cache.sqlite', 'data-private/wiki-cache.sqlite-journal', 'data-private/wiki-cache.sqlite-wal', 'data-private/view-state.json',
               'user/', 'run/', 'logs/', 'backups/', 'updates/', 'keys-private/', 'VERSION.json')

# ---- BE-17: find Python 3.11 or newer at run time (no hardcoded user folder), in this order:
#   1. py -3.11            (the py launcher; the real python.exe is resolved with: py -3.11 -c "import sys;print(sys.executable)")
#   2. python on PATH      (the Microsoft Store stub in ...\Microsoft\WindowsApps\ is skipped)
#   3. %LOCALAPPDATA%\Programs\Python\Python311\python.exe   (the per-user install, any user name)
#   4. <appRoot>\python\python.exe   (a Python bundled next to the app, e.g. by the portable drive kit), then the standard install folders
# Each candidate is run once to confirm it is Python 3.11 or newer. Returns the full path of python.exe, or $null.
function Invoke-Probe([string]$exe, [string[]]$argv) {     # runs a program, returns its trimmed stdout, or $null on any failure
  try {
    $ErrorActionPreference = 'Continue'
    $out = & $exe @argv 2>$null
    if ($LASTEXITCODE -ne 0) { return $null }
    return ((@($out) | ForEach-Object { [string]$_ }) -join ' ').Trim()
  } catch { return $null }
}
function Test-Python311([string]$exe) {
  if (-not $exe -or -not (Test-Path -LiteralPath $exe -PathType Leaf)) { return $false }
  if ($exe -match '(?i)[\\/]Microsoft[\\/]WindowsApps[\\/]') { return $false }   # Store stub: opens the Store instead of running Python
  $v = Invoke-Probe $exe @('-c', 'import sys;print(sys.version_info[0]*100+sys.version_info[1])')
  return ($v -match '^\d+$' -and [int]$v -ge 311)
}
function Find-Python {
  # 0. the python.exe handed in with -Python / BIBLE_PYTHON (must still be 3.11+)
  if ($PythonHint) {
    if (Test-Python311 $PythonHint) { return (Resolve-Path -LiteralPath $PythonHint).ProviderPath }
    Write-Host "The Python given with -Python / BIBLE_PYTHON is not Python 3.11 or newer or does not exist: $PythonHint; searching instead." -ForegroundColor Yellow
  }
  # 1. py -3.11
  $py = Get-Command py -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($py -and $py.Source) {
    $exe = Invoke-Probe $py.Source @('-3.11', '-c', 'import sys;print(sys.executable)')
    if ($exe -and (Test-Python311 $exe)) { return (Resolve-Path -LiteralPath $exe).ProviderPath }
  }
  # 2. python on PATH (all matches, Store stub skipped)
  foreach ($c in @(Get-Command python -CommandType Application -All -ErrorAction SilentlyContinue)) {
    if ($c.Source -and (Test-Python311 $c.Source)) { return $c.Source }
  }
  # 3. per-user install of the current user
  if ($env:LOCALAPPDATA) {
    $u = Join-Path $env:LOCALAPPDATA (N 'Programs/Python/Python311/python.exe')
    if (Test-Python311 $u) { return $u }
  }
  # 4. bundled Python next to the app (portable drive kit): <appRoot>\python\python.exe, or <appRoot>\python\Python311\python.exe
  foreach ($rel in 'python/python.exe', 'python/Python311/python.exe') {
    $b = Join-Path $Root (N $rel)
    if (Test-Python311 $b) { return $b }
  }
  return $null
}
function Write-NoPython {
  Write-Host 'Python 3.11 or newer was not found on this computer.' -ForegroundColor Red
  Write-Host 'Looked for: the py launcher (py -3.11), python on PATH, the per-user install in %LOCALAPPDATA%\Programs\Python\Python311, and a bundled python folder next to the app.'
  Write-Host 'Install Python 3.11 or newer from https://www.python.org/downloads/, then start Bible Explorer again.'
}

# The pid file run\server.pid is written at start. A pid is ours only if it is still a python process whose command line runs THIS app's app\server.py
# (full path, so another copy of the app or any other python is never touched). The python.exe path itself is not compared, because it is found at run time.
function Get-OurProcess {
  if (-not (Test-Path -LiteralPath $PidFile)) { return $null }
  $id = (Get-Content -LiteralPath $PidFile -Raw).Trim()
  if ($id -notmatch '^\d+$') { return $null }
  $p = Get-CimInstance Win32_Process -Filter "ProcessId = $id" -ErrorAction SilentlyContinue
  if (-not $p) { return $null }
  $isPython = ([string]$p.Name -match '(?i)^pythonw?(\.exe)?$') -or ([string]$p.ExecutablePath -match '(?i)[\\/]pythonw?\.exe$')
  if (-not $isPython) { return $null }
  $cl = ([string]$p.CommandLine) -replace '/', '\'
  $srv = $Server -replace '/', '\'
  if ($cl -and $cl.IndexOf($srv, [StringComparison]::OrdinalIgnoreCase) -ge 0) { return $p }
  return $null
}
function Test-Up { try { (Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 "$Url/api/books").StatusCode -eq 200 } catch { $false } }
function Stop-Ours {
  $p = Get-OurProcess
  if ($p) { Stop-Process -Id $p.ProcessId; for ($i = 0; $i -lt 40 -and (Get-Process -Id $p.ProcessId -ErrorAction SilentlyContinue); $i++) { Start-Sleep -Milliseconds 250 }
           Remove-Item $PidFile -ErrorAction SilentlyContinue; return "Bible Explorer stopped (pid $($p.ProcessId))" }
  elseif (Test-Path $PidFile) { return "pid in $PidFile is not a running Bible Explorer server; nothing signalled (pid file kept)" }
  else { return 'Bible Explorer is not running (no pid file)' }
}

# ---- signed update
function Write-UpdateLog([string]$msg) {
  New-Item -ItemType Directory -Force $Logs | Out-Null
  Add-Content -Path (Join-Path $Logs 'update.log') -Value ("{0}  {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz'), $msg) -Encoding UTF8
}
function Write-UpdateStatus([string]$state, [string]$msg, [string]$version) {
  New-Item -ItemType Directory -Force $Logs | Out-Null
  $o = [ordered]@{ state = $state; message = $msg; version = $version; at = (Get-Date -Format 'yyyy-MM-ddTHH:mm:sszzz') }
  [IO.File]::WriteAllText((Join-Path $Logs 'update-status.json'), ($o | ConvertTo-Json), (New-Object Text.UTF8Encoding $false))
}
function Get-Sha256Hex([byte[]]$bytes) { $h = [Security.Cryptography.SHA256]::Create(); try { -join ($h.ComputeHash($bytes) | ForEach-Object { $_.ToString('x2') }) } finally { $h.Dispose() } }
function Read-EntryBytes($entry) {
  $s = $entry.Open(); $ms = New-Object IO.MemoryStream
  try { $s.CopyTo($ms); return ,$ms.ToArray() } finally { $s.Dispose(); $ms.Dispose() }
}
function Test-Signature([byte[]]$data, [byte[]]$sig) {
  $rsa = New-Object Security.Cryptography.RSACryptoServiceProvider
  try {
    $p = New-Object Security.Cryptography.RSAParameters
    $p.Modulus = [Convert]::FromBase64String($PinnedKeyModulus); $p.Exponent = [Convert]::FromBase64String($PinnedKeyExponent)
    $rsa.ImportParameters($p)
    if ($rsa.KeySize -ne 3072) { return $false }
    return $rsa.VerifyData($data, $sig, [Security.Cryptography.HashAlgorithmName]::SHA256, [Security.Cryptography.RSASignaturePadding]::Pkcs1)
  } catch { return $false } finally { $rsa.Dispose() }
}
function Test-SafePath([string]$p) {
  if ([string]::IsNullOrWhiteSpace($p)) { return $false }
  if ($p.Contains('\')) { return $false }                                   # zip paths use '/', never '\'
  if ($p.StartsWith('/') -or $p -match '^[A-Za-z]:' -or $p.Contains(':') -or $p.StartsWith('//')) { return $false }
  foreach ($seg in $p.Split('/')) { if ($seg -eq '..' -or $seg -eq '.' -or $seg -eq '') { return $false } }
  return $true
}
function Test-ProtectedPath([string]$p) {
  foreach ($x in $Protected) { if ($x.EndsWith('/')) { if ($p.StartsWith($x, [StringComparison]::OrdinalIgnoreCase)) { return $true } } elseif ($p -ieq $x) { return $true } }
  return $false
}
function Get-InstalledVersion {
  $vf = Join-Path $Root 'VERSION.json'
  if (Test-Path $vf) { try { return [version]((Get-Content $vf -Raw | ConvertFrom-Json).version) } catch { } }
  return [version]'0.0.0.0'
}
# Verifies the whole package in memory. Returns @{ ok; reason; manifest; files (path -> bytes) }. Touches nothing on disk.
function Test-UpdatePackage([string]$zipPath) {
  Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
  $r = @{ ok = $false; reason = ''; manifest = $null; files = @{} }
  $z = $null
  try { $z = [IO.Compression.ZipFile]::OpenRead($zipPath) } catch { $r.reason = "the update file is not a readable zip ($($_.Exception.Message))"; return $r }
  try {
    $entries = @{}
    foreach ($e in $z.Entries) {
      $n = $e.FullName
      if ($n.EndsWith('/') -and $e.Length -eq 0) { if (-not (Test-SafePath ($n.TrimEnd('/')))) { $r.reason = "unsafe folder path in the zip: $n"; return $r }; continue }
      if (-not (Test-SafePath $n)) { $r.reason = "unsafe path in the zip (absolute, drive, '..' or backslash): $n"; return $r }
      if ($entries.ContainsKey($n.ToLowerInvariant())) { $r.reason = "the zip lists the same file twice: $n"; return $r }
      $entries[$n.ToLowerInvariant()] = $e
    }
    if (-not $entries.ContainsKey('manifest.json') -or -not $entries.ContainsKey('manifest.sig')) { $r.reason = 'manifest.json or its signature manifest.sig is missing'; return $r }
    $mBytes = Read-EntryBytes $entries['manifest.json']; $sBytes = Read-EntryBytes $entries['manifest.sig']
    if (-not (Test-Signature $mBytes $sBytes)) { $r.reason = 'the signature does not match the pinned Bible Explorer key (not built by the Bible Explorer box, or altered)'; return $r }
    $m = [Text.Encoding]::UTF8.GetString($mBytes) | ConvertFrom-Json
    if ($m.app -ne 'Bible Explorer' -or $m.format -ne 1) { $r.reason = 'the manifest is not a Bible Explorer update (format 1)'; return $r }
    if ($m.key_id -ne $PinnedKeyId) { $r.reason = 'the manifest names a different signing key'; return $r }
    try { $newV = [version]$m.version } catch { $r.reason = "unreadable version '$($m.version)'"; return $r }
    $curV = Get-InstalledVersion
    if ($newV -le $curV) { $r.reason = "version $newV is not newer than the installed $curV (downgrade or replay refused)"; return $r }
    if ($m.PSObject.Properties['package_kind'] -and [string]$m.package_kind -eq 'delta') {   # delta update: only valid on exactly the base version it was built against
      try { $baseV = [version]([string]$m.base_version) } catch { $r.reason = "this is a delta update with an unreadable base version '$($m.base_version)'; use the full package"; return $r }
      if ($curV -ne $baseV) { $r.reason = "this is a delta update for version $baseV but $curV is installed; use the full package instead"; return $r }
    }
    $listed = @{}
    foreach ($f in $m.files) {
      $p = [string]$f.path
      if (-not (Test-SafePath $p)) { $r.reason = "unsafe path in the manifest: $p"; return $r }
      if (Test-ProtectedPath $p) { $r.reason = "the update tries to write protected user data: $p"; return $r }
      if ($p -ieq 'manifest.json' -or $p -ieq 'manifest.sig') { $r.reason = 'the manifest lists itself'; return $r }
      $k = $p.ToLowerInvariant()
      if (-not $entries.ContainsKey($k)) { $r.reason = "a listed file is missing from the zip: $p"; return $r }
      $e = $entries[$k]
      if ($e.Length -ne [int64]$f.size) { $r.reason = "size mismatch for $p"; return $r }
      $b = Read-EntryBytes $e
      if ((Get-Sha256Hex $b) -ne ([string]$f.sha256).ToLowerInvariant()) { $r.reason = "sha256 mismatch for $p (the file was altered)"; return $r }
      $listed[$k] = $true; $r.files[$p] = $b
    }
    foreach ($k in $entries.Keys) { if ($k -ne 'manifest.json' -and $k -ne 'manifest.sig' -and -not $listed.ContainsKey($k)) { $r.reason = "the zip contains a file that is not in the signed manifest: $($entries[$k].FullName)"; return $r } }
    foreach ($x in @($m.retire)) { if ($x -and ((-not (Test-SafePath ([string]$x))) -or (Test-ProtectedPath ([string]$x)))) { $r.reason = "unsafe or protected path to retire: $x"; return $r } }
    if ($r.files.ContainsKey('pc/BibleExplorer.ps1')) {                          # a new launcher must pin the same key: key changes need a manual reinstall
      $txt = [Text.Encoding]::UTF8.GetString($r.files['pc/BibleExplorer.ps1'])
      if ($txt -notmatch [regex]::Escape("`$PinnedKeyModulus  = '$PinnedKeyModulus'")) { $r.reason = 'the included launcher pins a different signing key; a key change needs a manual reinstall'; return $r }
    }
    $r.ok = $true; $r.manifest = $m; return $r
  } finally { $z.Dispose() }
}
function Install-PendingUpdate {
  $upd = Join-Path $Root (N 'updates/Bible-Explorer-update.zip')
  if (-not (Test-Path $upd)) { return }
  $ts = Get-Date -Format 'yyyyMMdd-HHmmss'
  Write-Host 'Checking the waiting update...'
  $v = Test-UpdatePackage $upd
  if (-not $v.ok) {
    $rej = Join-Path $Root (N 'updates/rejected'); New-Item -ItemType Directory -Force $rej | Out-Null
    Move-Item $upd (Join-Path $rej "$ts-Bible-Explorer-update.zip") -Force
    Write-UpdateLog "REJECTED: $($v.reason). Nothing was installed; zip moved to updates\rejected\$ts-Bible-Explorer-update.zip"
    Write-UpdateStatus 'rejected' "The update was not installed: $($v.reason). Your current version is unchanged." ''
    Write-Host "Update rejected: $($v.reason)" -ForegroundColor Yellow; return
  }
  $m = $v.manifest; $ver = [string]$m.version
  if (-not $NoServer) { $s = Stop-Ours; Write-Host $s }
  $bk = Join-Path $Root (N "backups/$ts"); $created = New-Object Collections.Generic.List[string]
  try {
    # 1. backup: app\ and pc\ whole, every file that will be replaced or retired, user data, VERSION.json
    New-Item -ItemType Directory -Force $bk | Out-Null
    foreach ($d in 'app', 'pc') { $src = Join-Path $Root $d; if (Test-Path $src) { Copy-Item $src (Join-Path $bk $d) -Recurse -Force } }
    $toBackup = @($v.files.Keys) + @($m.retire) + @('data-private/conversations.sqlite', 'data-private/esv-cache.sqlite', 'VERSION.json', 'Start-BibleExplorer.cmd', 'Stop-BibleExplorer.cmd')
    foreach ($p in $toBackup) {
      if (-not $p) { continue }
      $src = Join-Path $Root (N $p)
      if ((Test-Path $src -PathType Leaf) -and -not ($p.StartsWith('app/') -or $p.StartsWith('pc/'))) {
        $dst = Join-Path $bk (N $p); New-Item -ItemType Directory -Force (Split-Path -Parent $dst) | Out-Null; Copy-Item $src $dst -Force }
    }
    $manifestCopy = Join-Path $bk 'backup-manifest.txt'
    Set-Content -Path $manifestCopy -Value (@("backup before update $ver") + @($toBackup | Where-Object { $_ })) -Encoding UTF8
    # 2. install from the verified bytes (never re-read from the zip)
    foreach ($p in $v.files.Keys) {
      $dst = Join-Path $Root (N $p)
      if (-not (Test-Path $dst)) { $created.Add($dst) }
      New-Item -ItemType Directory -Force (Split-Path -Parent $dst) | Out-Null
      $tmp = "$dst.updtmp"; [IO.File]::WriteAllBytes($tmp, $v.files[$p]); Move-Item $tmp $dst -Force
      if ((Get-Sha256Hex ([IO.File]::ReadAllBytes($dst))) -ne ([string]($m.files | Where-Object { $_.path -eq $p } | Select-Object -First 1).sha256)) { throw "written file does not match the manifest: $p" }
    }
    foreach ($x in @($m.retire)) { if ($x) { $src = Join-Path $Root (N $x); if (Test-Path $src -PathType Leaf) { Remove-Item $src -Force } } }   # already in the backup
    [IO.File]::WriteAllText((Join-Path $Root 'VERSION.json'), ([ordered]@{ version = $ver; installed_at = (Get-Date -Format 'yyyy-MM-ddTHH:mm:sszzz'); built_at = $m.built_at; key_id = $m.key_id } | ConvertTo-Json), (New-Object Text.UTF8Encoding $false))
    Remove-Item $upd -Force
    Get-ChildItem (Join-Path $Root 'backups') -Directory | Sort-Object Name -Descending | Select-Object -Skip 3 | Remove-Item -Recurse -Force
    Write-UpdateLog "INSTALLED version $ver ($($v.files.Count) files). Backup: backups\$ts"
    Write-UpdateStatus 'installed' "Update $ver installed ($($v.files.Count) files). A backup of the previous version is in backups\$ts." $ver
    Write-Host "Update $ver installed. Backup: $bk"
  } catch {
    $err = $_.Exception.Message
    try {                                                                          # roll back: restore every backed-up file, remove files the update added
      foreach ($f in $created) { if (Test-Path $f) { Remove-Item $f -Force } }
      foreach ($d in 'app', 'pc') { $b = Join-Path $bk $d; if (Test-Path $b) { Copy-Item (Join-Path $b '*') (Join-Path $Root $d) -Recurse -Force } }
      Get-ChildItem $bk -Recurse -File | Where-Object { $_.Name -ne 'backup-manifest.txt' } | ForEach-Object {
        $rel = $_.FullName.Substring($bk.Length + 1)
        if (-not ($rel.StartsWith((N 'app/')) -or $rel.StartsWith((N 'pc/')))) { $dst = Join-Path $Root $rel; New-Item -ItemType Directory -Force (Split-Path -Parent $dst) | Out-Null; Copy-Item $_.FullName $dst -Force } }
      if (-not (Test-Path (Join-Path $bk 'VERSION.json'))) { Remove-Item (Join-Path $Root 'VERSION.json') -ErrorAction SilentlyContinue }
      $rb = 'rolled back to the previous version'
    } catch { $rb = "ROLLBACK ALSO FAILED ($($_.Exception.Message)); restore by hand from backups\$ts" }
    $fail = Join-Path $Root (N 'updates/failed'); New-Item -ItemType Directory -Force $fail | Out-Null
    if (Test-Path $upd) { Move-Item $upd (Join-Path $fail "$ts-Bible-Explorer-update.zip") -Force }
    Write-UpdateLog "FAILED installing ${ver}: $err; $rb"
    Write-UpdateStatus 'failed' "The update $ver could not be installed ($err); $rb." $ver
    Write-Host "Update failed: $err; $rb" -ForegroundColor Yellow
  }
}

# The app window opens in the browser chosen by the user (Bible Explorer.exe asks on the first start and saves the answer
# in config\launcher.json; Settings and "Bible Explorer.exe" --choose-browser can change it):
#   "default"             the system default browser, opened plainly (any browser, including Chrome or Edge if it is the default)
#   "ungoogled-chromium"  the private open-source browser, searched in this order (Find-OpenBrowser):
#       1. <appRoot>\browser\ungoogled-chromium\chrome.exe, <appRoot>\browser\chrome.exe, <appRoot>\browser\<one subfolder>\chrome.exe
#       2. Chromium on PATH, then Chromium in %ProgramFiles%, %ProgramFiles(x86)%, %LOCALAPPDATA% (Chromium\Application)
#       3. Mozilla Firefox on PATH, then in %ProgramFiles%, %ProgramFiles(x86)%, %LOCALAPPDATA% (Mozilla Firefox)
#       4. the system default browser
#   "firefox"             Mozilla Firefox if installed, otherwise the same search as above
#   "<path>"              that browser program
# Google Chrome and Microsoft Edge are never searched for by name.
# Profiles: Chromium uses <app>\browser-profile-chromium, Firefox uses <app>\browser-profile-firefox, both inside the app folder.
function Get-LauncherChoice {
  $f = Join-Path $Root (N 'config/launcher.json')
  if (Test-Path -LiteralPath $f -PathType Leaf) {
    try { $c = Get-Content -LiteralPath $f -Raw | ConvertFrom-Json; if ($c.browser) { return [string]$c.browser } } catch { }
  }
  return 'default'
}
function Find-FirefoxList {
  $cands = @()
  foreach ($n in 'firefox', 'firefox.exe') { $c = Get-Command $n -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1; if ($c -and $c.Source) { $cands += $c.Source } }
  foreach ($b in @($env:ProgramFiles, ${env:ProgramFiles(x86)}, $env:LOCALAPPDATA)) { if ($b) { $cands += (Join-Path $b (N 'Mozilla Firefox/firefox.exe')) } }
  return $cands
}
function Find-OpenBrowser {
  $list = @()
  $bb = Join-Path $Root (N 'browser')
  $list += ,@((Join-Path $bb (N 'ungoogled-chromium/chrome.exe')), 'app-chromium')
  $list += ,@((Join-Path $bb 'chrome.exe'), 'app-chromium')
  if (Test-Path -LiteralPath $bb -PathType Container) {
    foreach ($d in (Get-ChildItem -LiteralPath $bb -Directory -ErrorAction SilentlyContinue | Sort-Object Name)) {
      if ($d.Name -ine 'ungoogled-chromium') { $list += ,@((Join-Path $d.FullName 'chrome.exe'), 'app-chromium-nested') }
    }
  }
  foreach ($n in 'chromium', 'chromium.exe') { $c = Get-Command $n -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1; if ($c -and $c.Source) { $list += ,@($c.Source, 'path-chromium') } }
  foreach ($b in @($env:ProgramFiles, ${env:ProgramFiles(x86)}, $env:LOCALAPPDATA)) { if ($b) { $list += ,@((Join-Path $b (N 'Chromium/Application/chrome.exe')), 'installed-chromium') } }
  foreach ($c in (Find-FirefoxList)) { $list += ,@($c, 'firefox') }
  foreach ($c in $list) { if ($c[0] -and (Test-Path -LiteralPath $c[0] -PathType Leaf)) { return [pscustomobject]@{ Exe = $c[0]; Kind = $c[1] } } }
  return [pscustomobject]@{ Exe = ''; Kind = 'default' }
}
function Resolve-Choice([string]$pref) {
  $p = $pref.Trim()
  if (-not $p -or $p -ieq 'default') { return [pscustomobject]@{ Exe = ''; Kind = 'default' } }
  if ($p -ieq 'firefox') {
    foreach ($c in (Find-FirefoxList)) { if (Test-Path -LiteralPath $c -PathType Leaf) { return [pscustomobject]@{ Exe = $c; Kind = 'firefox' } } }
  } elseif ($p -notmatch '^(?i)(ungoogled-chromium|private|opensource|open-source)$') {
    $full = if ([IO.Path]::IsPathRooted($p)) { $p } else { Join-Path $Root $p }
    if (Test-Path -LiteralPath $full -PathType Leaf) { return [pscustomobject]@{ Exe = $full; Kind = 'custom' } }
  }
  return Find-OpenBrowser
}
function Open-AppWindow([string]$exe, [string]$profileDir) {
  $bp = Join-Path $Root $profileDir; New-Item -ItemType Directory -Force $bp | Out-Null
  if ([IO.Path]::GetFileName($exe) -imatch '^firefox(\.exe)?$') {
    Start-Process -FilePath $exe -ArgumentList "-no-remote -profile `"$bp`" -new-window $Url"
  } else {
    Start-Process -FilePath $exe -ArgumentList "--app=$Url --user-data-dir=`"$bp`" --no-first-run --no-default-browser-check"
  }
}
function Open-Browser {
  $choice = $null
  if ($Browser -and $Browser -ne 'default') {
    if (Test-Path -LiteralPath $Browser -PathType Leaf) { $choice = [pscustomobject]@{ Exe = $Browser; Kind = 'given' } }
    else { Write-Host "The browser given with -Browser was not found: $Browser; using the saved choice instead." -ForegroundColor Yellow }
  } elseif ($Browser -eq 'default') { $choice = [pscustomobject]@{ Exe = ''; Kind = 'default' } }
  if (-not $choice) { $choice = Resolve-Choice (Get-LauncherChoice) }
  if ($choice.Exe) {
    $prof = if ([IO.Path]::GetFileName($choice.Exe) -imatch '^firefox(\.exe)?$') { 'browser-profile-firefox' } else { 'browser-profile-chromium' }
    Write-Host "Opening $($choice.Exe) ($($choice.Kind))"
    Open-AppWindow $choice.Exe $prof; return
  }
  Write-Host 'Opening the default browser.'
  try { Start-Process $Url } catch { Write-Host "The default browser could not be opened: $($_.Exception.Message). Open $Url yourself." -ForegroundColor Yellow }
}

if ($WaitPid -gt 0) { try { Wait-Process -Id $WaitPid -Timeout 60 -ErrorAction SilentlyContinue } catch { } }   # BE-18: let Bible Explorer.exe exit first (it cannot be replaced while running)

switch ($Cmd) {
  'update' { Install-PendingUpdate }
  'start' {
    try { Install-PendingUpdate } catch { Write-UpdateLog "update check error: $($_.Exception.Message)"; Write-UpdateStatus 'failed' "The update check failed: $($_.Exception.Message). Nothing was installed." '' }
    if (-not (Get-OurProcess)) {
      $Python = Find-Python
      if (-not $Python) { Write-NoPython; exit 2 }
      New-Item -ItemType Directory -Force $Run, $Logs | Out-Null
      $env:BIBLE_OLLAMA_HOST = 'http://127.0.0.1:11436'            # Dory bridge (forwards Ollama + serves dory2.0:4b)
      $env:BIBLE_OLLAMA_FALLBACK_HOST = 'http://127.0.0.1:11434'   # direct Ollama fallback when the bridge is down
      $env:BIBLE_HOST = '127.0.0.1'; $env:BIBLE_PORT = [string]$Port
      Remove-Item Env:BIBLE_AI_MODEL -ErrorAction SilentlyContinue   # use config: qwen3.5:9b answers, qwen3.5:4b planning + help
      # BE-18: the server's temporary files (SQLite temp files, etc.) go to <app>\tmp, not to C:\...\Temp. Only this one child sees the changed TEMP; it is restored right after.
      $Tmp = Join-Path $Root 'tmp'; New-Item -ItemType Directory -Force $Tmp | Out-Null
      $saveTemp = $env:TEMP; $saveTmp = $env:TMP; $env:TEMP = $Tmp; $env:TMP = $Tmp
      try {
        $p = Start-Process -FilePath $Python -ArgumentList "`"$Server`"" -WorkingDirectory (Join-Path $Root 'app') -WindowStyle Hidden -PassThru `
               -RedirectStandardOutput (Join-Path $Logs 'server.log') -RedirectStandardError (Join-Path $Logs 'server.err.log')
      } finally { $env:TEMP = $saveTemp; $env:TMP = $saveTmp }
      Set-Content -Path $PidFile -Value $p.Id -Encoding ascii
      for ($i = 0; $i -lt 40 -and -not (Test-Up); $i++) { Start-Sleep -Milliseconds 250 }
      if (Test-Up) { "Bible Explorer started (pid $($p.Id)) at $Url" } else { "Server did not answer yet; see $Logs\server.err.log" }
    } else { "Bible Explorer already running (pid $((Get-Content $PidFile -Raw).Trim()))" }
    if (-not $NoBrowser) { Open-Browser }
  }
  'stop' { Stop-Ours }
  'status' { $p = Get-OurProcess; if ($p) { "running pid $($p.ProcessId) $Url  (answers: $(Test-Up))" } else { 'not running' } }
}
