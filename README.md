# Shefo Island

Ultra-lightweight native Windows Dynamic Island built with zero third-party dependencies (Pure Python 3 stdlib + native signed Windows Win32 / GDI+ / CoreAudio / IPHlpApi / INetworkListManager APIs — 100% compatible with Windows 11 Smart App Control).

## Highlights
- **Live Wi-Fi Activity Monitor (Windows 11 24H2 Fixed!)**: Combines `INetworkListManager` (reads Wi-Fi SSID even with Windows Location Services OFF!) and `iphlpapi.dll` `GetIfTable2` (64-bit `InOctets`/`OutOctets` hardware counters) to display live SSID, signal strength %, Wi-Fi generation (Wi-Fi 4/5/6/6E/7), link speed (Mbps), real-time Download (`↓`) & Upload (`↑`) speeds, a 28-sample live sparkline graph, and Wi-Fi connect/disconnect/reconnect toasts.
- **Media Controls & Audio-Reactive Equalizer**: Real-time CoreAudio `IAudioMeterInformation` equalizer + `IAudioEndpointVolume` slider & HUD + Prev/Play-Pause/Next controls + track-change peek banner.
- **Quick Launch Apps**: 4×2 customizable app launcher grid.
- **Drag & Drop File Shelf**: Drop files onto Shefo Island (even while collapsed) to stash and open them quickly.
- **Timer & Focus (Pomodoro)**: Circular progress ring with `1m`, `5m`, `10m`, `25m`, and `Focus 25/5` presets.
- **System Health, Weather & Clipboard History**: CPU, Memory, Battery, Mic/Camera privacy dots, precise Open-Meteo weather with custom **Set City** geocoding (or Auto IP), and 10-item Clipboard History.
- **5 Glass Themes & 6 Positioning Options**: Obsidian, Midnight, Emerald, Amethyst, Carbon; snap to Top Left/Center/Right or Bottom Left/Center/Right (plus free drag, notch-docking, and instant click-outside collapse).
- **Zero Bloat**: `< 170 KB` total footprint on disk, zero Chromium/WebView2/Electron, ~20–25 MB RAM, `< 0.2%` idle CPU.

## Install & Launch
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1
```
This installs Shefo Island to `%LOCALAPPDATA%\ShefoIsland`, adds the **Shefo Island** shortcut to your Windows Desktop, registers **Launch at Startup**, and starts it immediately.
