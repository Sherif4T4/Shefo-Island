param(
    [string]$AppName = "",
    [string]$TrackTitle = ""
)
$ErrorActionPreference = 'SilentlyContinue'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes

$condBtn = New-Object System.Windows.Automation.PropertyCondition(
    [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
    [System.Windows.Automation.ControlType]::Button
)
$condTab = New-Object System.Windows.Automation.PropertyCondition(
    [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
    [System.Windows.Automation.ControlType]::TabItem
)

function Try-InvokeLikeButton($rootEl) {
    $btns = $rootEl.FindAll([System.Windows.Automation.TreeScope]::Descendants, $condBtn)
    foreach ($b in $btns) {
        $n = [string]$b.Current.Name
        if ([string]::IsNullOrWhiteSpace($n)) { continue }
        # Spotify Web Player & Desktop button labels
        if ($n -match '^(Add to Liked Songs|Save to Your Library|Add to Your Library)$') {
            $pat = $null
            if ($b.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern, [ref]$pat)) {
                $pat.Invoke()
                return "liked"
            }
        }
        if ($n -match '^(Remove from Liked Songs|Remove from Your Library|Add to playlist)$') {
            # Note: Spotify Web shows "Add to playlist" (checked green) after saving to Liked Songs,
            # or "Remove from Your Library"
            if ($n -match '^Remove from') {
                $pat = $null
                if ($b.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern, [ref]$pat)) {
                    $pat.Invoke()
                    return "unliked"
                }
            }
        }
    }
    return ""
}

# 1. Check Spotify Desktop first
$spotProcs = Get-Process -Name Spotify -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 }
foreach ($p in $spotProcs) {
    $el = [System.Windows.Automation.AutomationElement]::FromHandle($p.MainWindowHandle)
    $res = Try-InvokeLikeButton $el
    if ($res -ne "") { Write-Output $res; exit 0 }
}

# 2. Check Browser windows (Brave, Chrome, Edge, Firefox)
$browsers = @("brave", "chrome", "msedge", "firefox", "opera", "vivaldi")
$ordered = @()
if ($AppName -ne "") {
    $lo = $AppName.ToLower()
    foreach ($b in $browsers) { if ($lo -like "*$b*") { $ordered += $b } }
}
foreach ($b in $browsers) { if ($ordered -notcontains $b) { $ordered += $b } }

foreach ($bname in $ordered) {
    $procs = Get-Process -Name $bname -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 }
    foreach ($p in $procs) {
        $el = [System.Windows.Automation.AutomationElement]::FromHandle($p.MainWindowHandle)
        if ($null -eq $el) { continue }

        # Fast path: Spotify is already the active tab
        $res = Try-InvokeLikeButton $el
        if ($res -ne "") { Write-Output $res; exit 0 }

        # Background tab path: find Spotify tab in tab strip, briefly select it, invoke Like, restore previous tab!
        $tabs = $el.FindAll([System.Windows.Automation.TreeScope]::Descendants, $condTab)
        $prevTab = $null
        $spotTab = $null
        foreach ($t in $tabs) {
            $selPat = $null
            if ($t.TryGetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern, [ref]$selPat)) {
                if ($selPat.Current.IsSelected) { $prevTab = $t }
            }
            $tn = [string]$t.Current.Name
            if ($tn -match 'Spotify' -or ($TrackTitle -ne "" -and $tn -like "*$TrackTitle*")) {
                $spotTab = $t
            }
        }
        if ($null -ne $spotTab -and $spotTab -ne $prevTab) {
            $sp = $null
            if ($spotTab.TryGetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern, [ref]$sp)) {
                $sp.Select()
                Start-Sleep -Milliseconds 220
                $res = Try-InvokeLikeButton $el
                if ($null -ne $prevTab) {
                    $pp = $null
                    if ($prevTab.TryGetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern, [ref]$pp)) {
                        $pp.Select()
                    }
                }
                if ($res -ne "") { Write-Output $res; exit 0 }
            }
        }
    }
}

Write-Output "not_found"
exit 0
