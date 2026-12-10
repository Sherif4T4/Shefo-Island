$ErrorActionPreference = "Stop"

$projRoot = Split-Path -Parent $PSScriptRoot
$installDir = Join-Path $env:LOCALAPPDATA "ShefoIsland"

# Find signed Python 3 GUI runner (pythonw.exe)
$pyExe = (Get-Command python -ErrorAction Stop).Source
$pywExe = Join-Path (Split-Path -Parent $pyExe) "pythonw.exe"
if (-not (Test-Path $pywExe)) { $pywExe = $pyExe }

# Stop any running Shefo Island instance
Get-CimInstance Win32_Process -Filter "Name = 'pythonw.exe' OR Name = 'python.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -like "*ShefoIsland*main.pyw*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Milliseconds 300

# Deploy lightweight app files (~60 KB + 101 KB icon) locally so Windows Startup works even before WSL boots!
New-Item -ItemType Directory -Force -Path "$installDir\shefo_island" | Out-Null
New-Item -ItemType Directory -Force -Path "$installDir\assets" | Out-Null
Copy-Item "$projRoot\main.pyw" "$installDir\main.pyw" -Force
Copy-Item "$projRoot\shefo_island\*.py" "$installDir\shefo_island\" -Force
Copy-Item "$projRoot\shefo_island\*.ps1" "$installDir\shefo_island\" -Force
Copy-Item "$projRoot\assets\shefo_island.ico" "$installDir\assets\shefo_island.ico" -Force

$mainScript = Join-Path $installDir "main.pyw"
$icoPath = Join-Path $installDir "assets\shefo_island.ico"

# 1. Create Windows Desktop Shortcut ("Shefo Island.lnk") with custom icon
$desktopDir = [Environment]::GetFolderPath("Desktop")
$lnkPath = Join-Path $desktopDir "Shefo Island.lnk"
$wshell = New-Object -ComObject WScript.Shell
$shortcut = $wshell.CreateShortcut($lnkPath)
$shortcut.TargetPath = $pywExe
$shortcut.Arguments = "`"$mainScript`""
$shortcut.WorkingDirectory = $installDir
$shortcut.IconLocation = "$icoPath,0"
$shortcut.Description = "Shefo Island - Ultra-Lightweight Windows Dynamic Island"
$shortcut.Save()
Write-Host "Desktop shortcut created: $lnkPath" -ForegroundColor Cyan

# 2. Register Launch at Windows Startup (HKCU Run)
$runKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
$runCmd = "`"$pywExe`" `"$mainScript`""
Set-ItemProperty -Path $runKey -Name "ShefoIsland" -Value $runCmd
Write-Host "Startup entry registered: $runKey\ShefoIsland" -ForegroundColor Cyan

# 3. Calculate total app footprint on disk
$totalBytes = (Get-ChildItem $installDir -Recurse -File -Exclude "config.json" | Measure-Object -Property Length -Sum).Sum
Write-Host ("Total installed app size: {0:N0} bytes ({1:N1} KB)" -f $totalBytes, ($totalBytes / 1024.0)) -ForegroundColor Yellow

# 4. Launch Shefo Island detached via Explorer so it stays alive cleanly in the user session
Start-Process -FilePath "explorer.exe" -ArgumentList "`"$lnkPath`""
Write-Host "Shefo Island launched!" -ForegroundColor Green
