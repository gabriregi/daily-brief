# Creates the venv if needed and a Desktop shortcut. Add -Startup to also launch (hidden in tray) at login.
param([switch]$Startup)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$python = "$root\.venv\Scripts\python.exe"
if (-not (Test-Path $python)) { python -m venv "$root\.venv" }
& $python -m pip install --quiet --disable-pip-version-check -r "$root\requirements.txt"
if ($LASTEXITCODE -ne 0) { throw 'pip install failed' }
& $python "$root\app.py" --make-icon | Out-Null

$shell = New-Object -ComObject WScript.Shell
function New-HubShortcut($folder, $extra) {
    $link = $shell.CreateShortcut((Join-Path $folder 'Daily Brief.lnk'))
    $link.TargetPath = "$root\.venv\Scripts\pythonw.exe"
    $link.Arguments = "`"$root\app.py`"$extra"
    $link.WorkingDirectory = $root
    $link.IconLocation = "$root\icon.ico,0"
    $link.Save()
}
New-HubShortcut ([Environment]::GetFolderPath('Desktop')) ''
if ($Startup) { New-HubShortcut ([Environment]::GetFolderPath('Startup')) ' --hidden' }
