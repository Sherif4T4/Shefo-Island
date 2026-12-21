param(
    [string]$ArtDir = "$env:LOCALAPPDATA\ShefoIsland",
    [int]$ParentPid = 0
)
$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

if ($ParentPid -le 0) {
    try {
        $selfProc = Get-CimInstance Win32_Process -Filter "ProcessId=$PID" -ErrorAction SilentlyContinue
        if ($selfProc -and $selfProc.ParentProcessId) {
            $ParentPid = [int]$selfProc.ParentProcessId
        }
    } catch {}
}

function Write-OutputLine([string]$line) {
    try {
        [Console]::Out.WriteLine($line)
        [Console]::Out.Flush()
        return $true
    } catch {
        return $false
    }
}

Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]
function Await($op, $resType) {
    if ($null -eq $op) { return $null }
    $t = $asTaskGeneric.MakeGenericMethod($resType).Invoke($null, @($op))
    $t.Wait(3000) | Out-Null
    if ($t.IsCompleted -and -not $t.IsFaulted) { return $t.Result }
    return $null
}

$mgrType   = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType=WindowsRuntime]
$propsType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties, Windows.Media.Control, ContentType=WindowsRuntime]
$strmType  = [Windows.Storage.Streams.IRandomAccessStreamWithContentType, Windows.Storage.Streams, ContentType=WindowsRuntime]
$bufType   = [Windows.Storage.Streams.Buffer, Windows.Storage.Streams, ContentType=WindowsRuntime]
$drType    = [Windows.Storage.Streams.DataReader, Windows.Storage.Streams, ContentType=WindowsRuntime]
$mgr = Await ($mgrType::RequestAsync()) $mgrType
if ($null -eq $mgr) { exit 1 }

New-Item -ItemType Directory -Force -Path $ArtDir | Out-Null
$lastArtKey = ""
$artVer = 0
$artPath = ""

while ($true) {
    if ($ParentPid -gt 0 -and -not (Get-Process -Id $ParentPid -ErrorAction SilentlyContinue)) {
        break
    }
    try {
        $sess = $mgr.GetCurrentSession()
        if ($null -ne $sess) {
            $pb = $sess.GetPlaybackInfo()
            $status = [string]$pb.PlaybackStatus
            $playing = ($status -eq 'Playing')
            $valid = ($playing -or $status -eq 'Paused')
            $props = Await ($sess.TryGetMediaPropertiesAsync()) $propsType
            $title = if ($props) { [string]$props.Title } else { "" }
            $artist = if ($props) { [string]$props.Artist } else { "" }
            $appRaw = [string]$sess.SourceAppUserModelId
            $tl = $sess.GetTimelineProperties()
            $startS = if ($tl) { [double]$tl.StartTime.TotalSeconds } else { 0.0 }
            $endS   = if ($tl) { [double]$tl.EndTime.TotalSeconds } else { 0.0 }
            $posS   = if ($tl) { [double]$tl.Position.TotalSeconds } else { 0.0 }
            $dur    = [Math]::Max(0.0, $endS - $startS)
            $pos    = [Math]::Max(0.0, [Math]::Min($dur, $posS - $startS))
            $tlUpd  = if ($tl -and $tl.LastUpdatedTime.Year -gt 2000) { [Math]::Round($tl.LastUpdatedTime.ToUnixTimeMilliseconds() / 1000.0, 2) } else { 0.0 }

            $key = "$appRaw|$artist|$title"
            if ($valid -and $title -ne "" -and $key -ne $lastArtKey) {
                $lastArtKey = $key
                $artVer++
                $artPath = ""
                if ($props -and $null -ne $props.Thumbnail) {
                    $strm = Await ($props.Thumbnail.OpenReadAsync()) $strmType
                    if ($null -ne $strm -and $strm.Size -gt 0 -and $strm.Size -lt 5242880) {
                        $netStream = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($strm)
                        $ms = New-Object System.IO.MemoryStream
                        $netStream.CopyTo($ms)
                        $bytes = $ms.ToArray()
                        $ms.Dispose()
                        $netStream.Dispose()
                        $strm.Dispose()
                        if ($bytes.Length -gt 64) {
                            $outFile = Join-Path $ArtDir ("art_" + ($artVer % 2) + ".img")
                            [System.IO.File]::WriteAllBytes($outFile, $bytes)
                            $artPath = $outFile
                        }
                    }
                }
            }

            $obj = [ordered]@{
                has     = ($valid -and $title -ne "")
                playing = $playing
                app     = $appRaw
                title   = $title
                artist  = $artist
                pos     = [Math]::Round($pos, 2)
                dur     = [Math]::Round($dur, 2)
                tl_upd  = $tlUpd
                art_ver = $artVer
                art     = $artPath
            }
            if (-not (Write-OutputLine ($obj | ConvertTo-Json -Compress))) { break }
        } else {
            if (-not (Write-OutputLine '{"has":false,"playing":false}')) { break }
        }
    } catch {
        if (-not (Write-OutputLine '{"has":false,"playing":false}')) { break }
    }
    Start-Sleep -Milliseconds 350
}
