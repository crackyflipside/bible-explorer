# Saves a full-screen PNG of the primary display to <appRoot>\logs\screen.png (the logs folder next to this pc folder; System.Drawing; nothing installed).
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$b = [System.Windows.Forms.SystemInformation]::VirtualScreen
$bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
$g = [System.Drawing.Graphics]::FromImage($bmp); $g.CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size)
$logs = Join-Path (Split-Path -Parent $PSScriptRoot) 'logs'; New-Item -ItemType Directory -Force -Path $logs | Out-Null; $out = Join-Path $logs 'screen.png'; $bmp.Save($out, [System.Drawing.Imaging.ImageFormat]::Png); $g.Dispose(); $bmp.Dispose(); $out
