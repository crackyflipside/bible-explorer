# BE-33: make sharper versions of the ESV Study Bible images, on this PC only. One run does both steps:
#   1. vector: maps, charts, diagrams (and flat-colour plans) -> data-private\images-hd\<stem>.svg   with tools\vtracer\vtracer.exe
#   2. upscale: illustrations / photos -> data-private\images-hd\<stem>@4x.png (4x)   with tools\realesrgan\ (Real-ESRGAN ncnn Vulkan, GPU)
#   powershell -ExecutionPolicy Bypass -File "<install drive>\Bible Explorer\pc\Make-HD-Images.ps1"
# Options: [-Root DIR] [-Tile 200] [-WaitForOllama] [-Limit N] [-DryRun] [-Force]
# Reads (read-only): data-private\esvsb-media\, tools\vtracer\, tools\realesrgan\, and manifest.csv overrides if present.
# Writes only inside the app folder: data-private\images-hd\ (SVG, @4x PNG, manifest.csv, borderline.txt, classify.json, tmp\),
# logs\images-hd.log, logs\images-hd-progress.json. Installs nothing, changes no settings, starts nothing else.
# Resumable: finished SVGs and 4x images are kept; run it again after an interruption or after editing overrides in manifest.csv.
# Originals stay untouched in data-private\esvsb-media\ next to the results folder.
param([string]$Root = '', [int]$Tile = 200, [switch]$WaitForOllama, [int]$Limit = 0, [switch]$DryRun, [switch]$Force,
      [string]$Exe = '', [string]$VTracer = '', [string]$Images = '')
$ErrorActionPreference = 'Stop'
if (-not $Root) { $Root = Split-Path -Parent $PSScriptRoot }
$Root = (Resolve-Path $Root).Path
$Media = if ($Images) { $Images } else { Join-Path $Root 'data-private\esvsb-media' }
$Out = Join-Path $Root 'data-private\images-hd'
$Tmp = Join-Path $Out 'tmp'
$Logs = Join-Path $Root 'logs'
$Tool = if ($Exe) { $Exe } else { Join-Path $Root 'tools\realesrgan\realesrgan-ncnn-vulkan.exe' }
$VT = if ($VTracer) { $VTracer } else { Join-Path $Root 'tools\vtracer\vtracer.exe' }
$ModelDir = Join-Path (Split-Path -Parent $Tool) 'models'
$SettingsId = 'be33-v1'
$Pinned = @{}
if (-not $Exe) {
  $Pinned[(Join-Path $Root 'tools\realesrgan\realesrgan-ncnn-vulkan.exe')] = '07e49f7cbb4ede01ae4dd4c399d3a7e5846e3d2085c3128eff881e55cb7b1a0c'
  $Pinned[(Join-Path $Root 'tools\realesrgan\vcomp140.dll')] = '8f72ef2e483465444b2059fc6744d6cb22cd8d8a27f6fa56befd2a42dcd0f78b'
  $Pinned[(Join-Path $Root 'tools\realesrgan\models\realesrgan-x4plus.bin')] = '713ee713b0353afaa27976f0563a64a5043bd70b9bd8936c2e26e25ebcdbcddf'
  $Pinned[(Join-Path $Root 'tools\realesrgan\models\realesrgan-x4plus.param')] = '35330ececcea33b6c397a72548e788d5d53becee4734c50b7fada36e89f10a86'
}
if (-not $VTracer) { $Pinned[(Join-Path $Root 'tools\vtracer\vtracer.exe')] = 'e74b067c89dbd619d6611236f59ee771fc2ebb643dd98b479b4d65801bfce56b' }
New-Item -ItemType Directory -Force -Path $Out, $Logs | Out-Null
$LogFile = Join-Path $Logs 'images-hd.log'
function Log([string]$m) { $l = '{0}  {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $m; Add-Content -Path $LogFile -Value $l -Encoding UTF8; Write-Host $l }
function Progress-Write($done, $total, $cur, $state) {
  $o = @{ done = $done; total = $total; current = $cur; state = $state; updated = (Get-Date -Format 's') }
  [IO.File]::WriteAllText((Join-Path $Logs 'images-hd-progress.json'), ($o | ConvertTo-Json), (New-Object Text.UTF8Encoding $false))
}
function Q([string]$s) { '"' + $s + '"' }
Log "start: root=$Root tile=$Tile"

# image size + alpha from the file header (PNG IHDR / JPEG SOF)
function Image-Info([string]$path) {
  $b = [IO.File]::ReadAllBytes($path)
  if ($b.Length -gt 25 -and $b[0] -eq 0x89 -and $b[1] -eq 0x50) {
    $w = ([int]$b[16] -shl 24) -bor ([int]$b[17] -shl 16) -bor ([int]$b[18] -shl 8) -bor [int]$b[19]
    $h = ([int]$b[20] -shl 24) -bor ([int]$b[21] -shl 16) -bor ([int]$b[22] -shl 8) -bor [int]$b[23]
    return @{ w = $w; h = $h; alpha = ($b[25] -eq 4 -or $b[25] -eq 6); pal = ($b[25] -eq 3) }
  }
  if ($b.Length -gt 4 -and $b[0] -eq 0xFF -and $b[1] -eq 0xD8) {
    $i = 2
    while ($i + 9 -lt $b.Length) {
      if ($b[$i] -ne 0xFF) { $i++; continue }
      $m = $b[$i + 1]
      if ($m -eq 0xFF) { $i++; continue }
      if ($m -ge 0xC0 -and $m -le 0xCF -and $m -ne 0xC4 -and $m -ne 0xC8 -and $m -ne 0xCC) {
        $h = ([int]$b[$i + 5] -shl 8) -bor [int]$b[$i + 6]; $w = ([int]$b[$i + 7] -shl 8) -bor [int]$b[$i + 8]
        return @{ w = $w; h = $h; alpha = $false; pal = $false }
      }
      $len = ([int]$b[$i + 2] -shl 8) -bor [int]$b[$i + 3]; $i += 2 + $len
    }
  }
  throw "cannot read image size: $path"
}

# ---- pinned tools check (sha256)
foreach ($k in $Pinned.Keys) {
  if (-not (Test-Path $k -PathType Leaf)) { Log "ERROR: missing $k (unpack the tools zip into the app folder first)"; exit 2 }
  $h = (Get-FileHash -Algorithm SHA256 -Path $k).Hash.ToLowerInvariant()
  if ($h -ne $Pinned[$k]) { Log "ERROR: sha256 mismatch for $k. Nothing was run."; exit 2 }
}
if (-not (Test-Path $VT -PathType Leaf) -or -not (Test-Path $Tool -PathType Leaf)) { Log 'ERROR: vtracer or the upscaler not found'; exit 2 }
Log 'pinned tools verified (sha256)'
if (-not (Test-Path $Media)) { Log "ERROR: images folder not found: $Media"; exit 2 }

# ---- colour statistic (top-16 colour share) for illustrations: System.Drawing on Windows; otherwise illustrations count as shaded
$UseGdi = $false
try { Add-Type -AssemblyName System.Drawing -ErrorAction Stop; $null = [Drawing.Bitmap].GetMethod('GetPixel'); $probe = New-Object Drawing.Bitmap 2, 2; $probe.Dispose(); $UseGdi = $true } catch { $UseGdi = $false }
function Top16([string]$path) {
  if (-not $UseGdi) { return -1 }
  $img = [Drawing.Image]::FromFile($path)
  try {
    $s = [Math]::Min(1.0, 800.0 / [Math]::Max($img.Width, $img.Height))
    $w = [Math]::Max(1, [int]($img.Width * $s)); $h = [Math]::Max(1, [int]($img.Height * $s))
    $bmp = New-Object Drawing.Bitmap $w, $h; $g = [Drawing.Graphics]::FromImage($bmp); $g.Clear([Drawing.Color]::White); $g.DrawImage($img, 0, 0, $w, $h); $g.Dispose()
    $cnt = @{}
    for ($y = 0; $y -lt $h; $y += 2) { for ($x = 0; $x -lt $w; $x += 2) { $c = $bmp.GetPixel($x, $y); $k = (([int]$c.R -shr 3) -shl 10) -bor (([int]$c.G -shr 3) -shl 5) -bor ([int]$c.B -shr 3); $cnt[$k] = 1 + [int]$cnt[$k] } }
    $bmp.Dispose()
    $tot = 0; foreach ($v in $cnt.Values) { $tot += $v }
    $top = ($cnt.Values | Sort-Object -Descending | Select-Object -First 16 | Measure-Object -Sum).Sum
    return [Math]::Round($top / [Math]::Max(1, $tot), 4)
  } finally { $img.Dispose() }
}
# 2x enlargement (Lanczos-like high quality bicubic) before tracing, so small labels keep their shape
function Make-2x([string]$src, [string]$dst) {
  if ($UseGdi) {
    $img = [Drawing.Image]::FromFile($src)
    try {
      $bmp = New-Object Drawing.Bitmap ($img.Width * 2), ($img.Height * 2)
      $g = [Drawing.Graphics]::FromImage($bmp); $g.Clear([Drawing.Color]::White)
      $g.InterpolationMode = [Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic; $g.PixelOffsetMode = [Drawing.Drawing2D.PixelOffsetMode]::HighQuality
      $g.DrawImage($img, 0, 0, $img.Width * 2, $img.Height * 2); $g.Dispose()
      $bmp.Save($dst, [Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose()
    } finally { $img.Dispose() }
    return
  }
  $py = Get-Command python3 -ErrorAction SilentlyContinue
  if ($py) { & $py.Source -c "import sys; from PIL import Image; im=Image.open(sys.argv[1]).convert('RGBA'); bg=Image.new('RGBA', im.size, (255,255,255,255)); bg.alpha_composite(im); bg.convert('RGB').resize((im.width*2, im.height*2), Image.LANCZOS).save(sys.argv[2])" $src $dst; if (Test-Path $dst) { return } }
  throw 'no image resizer available (System.Drawing)'
}

# ---- classification: file names first, colour statistic for illustrations, overrides in manifest.csv win
$ovr = @{}
$mc = Join-Path $Out 'manifest.csv'
if (Test-Path $mc) { foreach ($r in Import-Csv -Encoding UTF8 $mc) { $v = ([string]$r.override).Trim().ToLowerInvariant(); if ($v -in @('vector', 'upscale', 'skip')) { $ovr[$r.file] = $v } } }
$HebCover = '^(cover-image|aleph|beth|gimel|daleth|he|waw|zayin|heth|teth|yod|kaph|lamedh|mem|nun|samekh|ayin|pe|tsadhe|qoph|resh|sin|shin|taw)\.'
$all = Get-ChildItem -LiteralPath $Media -File | Where-Object { $_.Name -match '\.(jpe?g|png|gif|webp)$' } | Sort-Object Name
$rows = @()
foreach ($f in $all) {
  $n = $f.Name; $low = $n.ToLowerInvariant(); $border = $false; $t16 = ''
  if ($low -match '^(map|chart|diagram)[-_]') { $auto = 'vector'; $why = 'file name' }
  elseif ($low -match $HebCover) { $auto = 'skip'; $why = 'not a study-Bible media image (letter glyph / cover)' }
  elseif ($low -match '^illustration') {
    $t16 = Top16 $f.FullName
    if ($t16 -ge 0.90) { $auto = 'vector'; $why = "illustration but flat-colour (top16 $t16)"; $border = $t16 -lt 0.93 }
    else { $auto = 'upscale'; $why = $(if ($t16 -ge 0) { "illustration, shaded (top16 $t16)" } else { 'illustration' }); $border = ($t16 -ge 0.80) }
  }
  else { $auto = 'upscale'; $why = 'other image name' }   # stand-in / other names: colour check not needed
  $act = if ($ovr.ContainsKey($n)) { $ovr[$n] } else { $auto }
  $rows += [pscustomobject]@{ file = $n; stem = [IO.Path]::GetFileNameWithoutExtension($n); path = $f.FullName; auto = $auto; reason = $why; borderline = $(if ($border) { 'yes' } else { '' }); override = $(if ($ovr.ContainsKey($n)) { $ovr[$n] } else { '' }); action = $act; top16 = $t16 }
}
$vec = @($rows | Where-Object { $_.action -eq 'vector' }); $ups = @($rows | Where-Object { $_.action -eq 'upscale' })
Log ("classified {0} images: vector {1}, upscale {2}, skip {3}, borderline {4}" -f $rows.Count, $vec.Count, $ups.Count, @($rows | Where-Object { $_.action -eq 'skip' }).Count, @($rows | Where-Object { $_.borderline }).Count)

function Write-Manifest {
  $mrows = foreach ($r in $rows) {
    $svg = if (Test-Path (Join-Path $Out "$($r.stem).svg")) { "$($r.stem).svg" } else { '' }
    $up = if (Test-Path (Join-Path $Out "$($r.stem)@4x.png")) { "$($r.stem)@4x.png" } else { '' }
    [pscustomobject]@{ file = $r.file; stem = $r.stem; top16 = $r.top16; auto = $r.auto; reason = $r.reason; borderline = $r.borderline; override = $r.override; action = $r.action; svg = $svg; upscaled = $up }
  }
  $mrows | Export-Csv -Path $mc -NoTypeInformation -Encoding UTF8
  $b = @($rows | Where-Object { $_.borderline })
  $lines = @("Borderline images ($($b.Count)): the automatic class was close to the line. To change one, put vector, upscale or skip in the override column of manifest.csv and run the script again.", '') + @($b | ForEach-Object { '{0,-60} auto={1,-8} {2}' -f $_.file, $_.auto, $_.reason })
  [IO.File]::WriteAllLines((Join-Path $Out 'borderline.txt'), [string[]]$lines, (New-Object Text.UTF8Encoding $false))
  $items = [ordered]@{}
  foreach ($r in $rows) { $items[$r.file] = @{ action = $r.action } }
  [IO.File]::WriteAllText((Join-Path $Out 'classify.json'), (@{ settings = $SettingsId; items = $items } | ConvertTo-Json -Depth 4), (New-Object Text.UTF8Encoding $false))
}

$vtodo = @($vec | Where-Object { $d = Join-Path $Out "$($_.stem).svg"; $Force -or -not ((Test-Path $d) -and (Get-Item $d).LastWriteTime -ge (Get-Item $_.path).LastWriteTime) })
$utodo = @($ups | Where-Object { $Force -or -not (Test-Path (Join-Path $Out "$($_.stem)@4x.png")) })
Log ("vector: {0} images, {1} already done, {2} to do" -f $vec.Count, ($vec.Count - $vtodo.Count), $vtodo.Count)
Log ("upscale: {0} images, {1} already done, {2} to do" -f $ups.Count, ($ups.Count - $utodo.Count), $utodo.Count)
if ($Limit -gt 0) { $vtodo = @($vtodo | Select-Object -First $Limit); $utodo = @($utodo | Select-Object -First $Limit) }
if ($DryRun) { Write-Manifest; $vtodo | ForEach-Object { Write-Host ("  would vectorize " + $_.file) }; $utodo | ForEach-Object { Write-Host ("  would upscale " + $_.file) }; Progress-Write 0 ($vec.Count + $ups.Count) '' 'dry-run'; exit 0 }
New-Item -ItemType Directory -Force -Path $Tmp | Out-Null

# ---- step 1: vectorize
$vfail = 0; $i = 0; $t0 = Get-Date
foreach ($t in $vtodo) {
  $i++
  $dst = Join-Path $Out "$($t.stem).svg"; $big = Join-Path $Tmp "$($t.stem).2x.png"; $part = Join-Path $Tmp "$($t.stem).part.svg"
  Progress-Write ($i - 1) ($vtodo.Count + $utodo.Count) $t.file 'vectorizing'
  try {
    $inf = Image-Info $t.path
    Make-2x $t.path $big
    foreach ($p in @($part)) { if (Test-Path $p) { Remove-Item $p -Force } }
    $argv = @((Q $big), (Q $part), '--filter-speckle', '1', '--color-precision', '8', '--gradient-step', '6', '--path-precision', '2')
    $p = Start-Process -FilePath $VT -ArgumentList $argv -NoNewWindow -PassThru; $null = $p.Handle   # cache the handle: else ExitCode is $null in Windows PowerShell 5.1
    try { $p.PriorityClass = 'BelowNormal' } catch {}
    if (-not $p.WaitForExit(900000)) { try { $p.Kill() } catch {}; throw 'vtracer timed out' }
    $p.WaitForExit()
    $code = $p.ExitCode
    if (($null -ne $code -and $code -ne 0) -or -not (Test-Path $part)) { throw "vtracer exit code $code$(if (-not (Test-Path $part)) { ' (no output file)' })" }
    $svg = [IO.File]::ReadAllText($part)
    if ($svg -match '(?i)<\s*(script|foreignObject|image)\b|\son[a-z]+\s*=|javascript:|(?:xlink:)?href\s*=') { throw 'unexpected active or external content in SVG' }
    $m = [regex]::Match($svg, '<svg\b[^>]*>'); if (-not $m.Success) { throw 'no <svg> tag' }
    if ($svg -notmatch '</svg>\s*$') { throw 'SVG is incomplete' }
    $tag = $m.Value
    $vw = [regex]::Match($tag, 'width="([\d.]+)"'); $vh = [regex]::Match($tag, 'height="([\d.]+)"')
    $tw = if ($vw.Success) { $vw.Groups[1].Value } else { [string]($inf.w * 2) }; $th = if ($vh.Success) { $vh.Groups[1].Value } else { [string]($inf.h * 2) }
    $new = [regex]::Replace($tag, '\s(width|height)="[^"]*"', '')
    $new = $new.TrimEnd('>').TrimEnd('/') + (' width="{0}" height="{1}" viewBox="0 0 {2} {3}">' -f $inf.w, $inf.h, $tw, $th)
    $svg = $svg.Substring(0, $m.Index) + $new + $svg.Substring($m.Index + $m.Length)
    [IO.File]::WriteAllText($part, $svg, (New-Object Text.UTF8Encoding $false))
    Move-Item -LiteralPath $part -Destination $dst -Force
    $el = ((Get-Date) - $t0).TotalSeconds
    Write-Progress -Activity 'Vectorizing maps, charts and diagrams' -Status "$i / $($vtodo.Count): $($t.file)" -PercentComplete ([int](100 * $i / [Math]::Max(1, $vtodo.Count)))
    Log ("vector [{0}/{1}] {2}  ({3:n0}s elapsed)" -f $i, $vtodo.Count, $t.file, $el)
  } catch { $vfail++; Log ("vector [{0}/{1}] FAILED {2}: {3}" -f $i, $vtodo.Count, $t.file, $_.Exception.Message) }
  foreach ($p in @($big, $part)) { if (Test-Path $p) { Remove-Item $p -Force -ErrorAction SilentlyContinue } }
}
Write-Progress -Activity 'Vectorizing maps, charts and diagrams' -Completed
Log ("vector step finished: {0} failed, {1:n0}s" -f $vfail, ((Get-Date) - $t0).TotalSeconds)

# ---- Ollama: shared GPU memory
function Ollama-Busy { try { $r = Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/ps' -TimeoutSec 3; return (@($r.models).Count -gt 0) } catch { return $false } }
if ($utodo.Count -and (Ollama-Busy)) {
  if ($WaitForOllama) { Log 'Ollama has a model loaded; waiting until it is free...'; while (Ollama-Busy) { Start-Sleep -Seconds 20 }; Log 'Ollama is free now' }
  else { Log 'note: Ollama has a model loaded (shared GPU memory). Going ahead at low priority with small tiles; use -WaitForOllama to wait instead.' }
}

# ---- step 2: GPU upscale 4x
$ufail = 0; $i = 0; $t1 = Get-Date
foreach ($t in $utodo) {
  $i++
  $dst = Join-Path $Out "$($t.stem)@4x.png"; $part = Join-Path $Tmp "$($t.stem)@4x.part.png"
  Progress-Write ($vtodo.Count + $i - 1) ($vtodo.Count + $utodo.Count) $t.file 'upscaling'
  try {
    $inf = Image-Info $t.path; $w = $inf.w; $h = $inf.h
    if ($inf.alpha) { Log ("note: {0} has transparency; the upscaler reads its colour channels only" -f $t.file) }
    if (Test-Path $part) { Remove-Item $part -Force }
    $argv = @('-i', (Q $t.path), '-o', (Q $part), '-s', '4', '-n', 'realesrgan-x4plus', '-t', "$Tile", '-j', '1:1:1', '-m', (Q $ModelDir), '-f', 'png')
    $p = Start-Process -FilePath $Tool -ArgumentList $argv -WorkingDirectory (Split-Path -Parent $Tool) -NoNewWindow -PassThru; $null = $p.Handle   # cache the handle: else ExitCode is $null in Windows PowerShell 5.1
    try { $p.PriorityClass = 'BelowNormal' } catch {}
    $p.WaitForExit()
    $code = $p.ExitCode
    if (($null -ne $code -and $code -ne 0) -or -not (Test-Path $part)) { throw "upscaler exit code $code$(if (-not (Test-Path $part)) { ' (no output file)' })" }
    $oi = Image-Info $part; $ow = $oi.w; $oh = $oi.h
    if ($ow -ne 4 * $w -or $oh -ne 4 * $h) { throw "unexpected output size ${ow}x${oh} for ${w}x${h}" }
    Move-Item -LiteralPath $part -Destination $dst -Force
    $el = ((Get-Date) - $t1).TotalSeconds; $eta = [int]($el / $i * ($utodo.Count - $i))
    Write-Progress -Activity 'Upscaling study-Bible illustrations 4x' -Status "$i / $($utodo.Count): $($t.file)" -PercentComplete ([int](100 * $i / [Math]::Max(1, $utodo.Count)))
    Log ("upscale [{0}/{1}] {2}  {3}x{4} -> {5}x{6}  ({7:n0}s elapsed, about {8:n0}s left)" -f $i, $utodo.Count, $t.file, $w, $h, $ow, $oh, $el, $eta)
  } catch { $ufail++; Log ("upscale [{0}/{1}] FAILED {2}: {3}" -f $i, $utodo.Count, $t.file, $_.Exception.Message); if (Test-Path $part) { Remove-Item $part -Force -ErrorAction SilentlyContinue } }
}
Write-Progress -Activity 'Upscaling study-Bible illustrations 4x' -Completed
Remove-Item $Tmp -Recurse -Force -ErrorAction SilentlyContinue
Write-Manifest
$failed = $vfail + $ufail
Progress-Write ($vtodo.Count + $utodo.Count - $failed) ($vtodo.Count + $utodo.Count) '' $(if ($failed) { 'finished with failures' } else { 'finished' })
Log ("finished: vector {0} failed, upscale {1} failed, {2:n0}s total. Results in {3}" -f $vfail, $ufail, ((Get-Date) - $t0).TotalSeconds, $Out)
if ($failed) { exit 1 } else { exit 0 }
