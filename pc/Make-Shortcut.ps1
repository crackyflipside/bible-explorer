# Creates the shortcut "Bible Explorer.lnk" (one .lnk file; no startup entry, service or task).
#   Make-Shortcut.ps1                 -> on the Desktop (that file lives on the drive that holds the Desktop, usually C:)
#   Make-Shortcut.ps1 -Dir "E:\"      -> in that folder instead, e.g. the root of the external drive, so nothing is written to C:
# Target: "Bible Explorer.exe" in the app folder when it is there (portable launcher), otherwise Start-BibleExplorer.cmd.
# The shortcut's target path contains the drive letter it was made with; if the drive gets another letter, make the shortcut again
# (or pin the letter in Disk Management), or just double-click "Bible Explorer.exe" on the drive: the exe itself never depends on the letter.
param([string]$Dir = '')
$Root = Split-Path -Parent $PSScriptRoot
if (-not $Dir) { $Dir = [Environment]::GetFolderPath('Desktop') }
$lnk = Join-Path $Dir 'Bible Explorer.lnk'
$exe = Join-Path $Root 'Bible Explorer.exe'
$target = if (Test-Path -LiteralPath $exe) { $exe } else { Join-Path $Root 'Start-BibleExplorer.cmd' }
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
$s.TargetPath = $target; $s.WorkingDirectory = $Root; $s.WindowStyle = 7
$s.Description = 'Bible Explorer (local, personal)'
$ico = Join-Path $PSScriptRoot 'BibleExplorer.ico'; if (Test-Path -LiteralPath $ico) { $s.IconLocation = "$ico,0" }
$s.Save()
"created $lnk -> $target : $(Test-Path -LiteralPath $lnk)"
