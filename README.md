# CornerPad Studio

A lightweight, standalone Windows Precision Touchpad edge-control utility written in pure Python (`ctypes` + `tkinter`, **zero external runtime dependencies**). Tested on the **ASUS TUF Gaming A15** (`ELAN1203`, `04F3:307A`).

## Features

- **Edge & Corner Controls:** Slide or tap along the left, right, bottom, and optional top edges of your Precision Touchpad.
- **Hardware Palm Rejection:** Reads `USAGE_CONFIDENCE` (`0x47`) directly from HID reports to ignore accidental palm touches.
- **Smart Corner Disambiguation:** Starting in the bottom-left or bottom-right corner smoothly locks based on drag direction (vertical → side edge, horizontal → bottom edge).
- **Strict Zone Boundaries:** Dragging out into the center immediately cancels the gesture and releases cursor freeze.
- **Cursor & Click Suppression:** Low-level `WH_MOUSE_LL` hook freezes accidental pointer movement while touching an active edge, with automatic stale-contact & lease expiry failsafes.
- **Silent Volume Control:** Uses Windows Core Audio COM (`IAudioEndpointVolume`) directly — zero Windows volume flyout popup.
- **Warm Rotary Dial Sound:** 48 kHz stereo synthesized tactile ticks (`Warm Felt`, `Bamboo Drop`, `Brass Detent`, or `Windows Click`).
- **10 Assignable Actions:** Brightness, Volume, Video Seek (`←/→`, `J/L`, `Shift+←/→`, or custom), Scroll, Switch Tabs, Play/Pause, Mute Toggle, Prev/Next Track, Alt+Tab, Task View (`Win+Tab`), or Disabled.
- **Context-Aware:** Per-app profiles (`chrome.exe`, `vlc.exe`, `code.exe`, `spotify.exe`, or custom), app exclusions, and fullscreen auto-pause.
- **Modern Dark UI:** Live edge map, rotating rotary dial ring, custom capsule toggles & sliders, 5 switchable accents, Edge Calibration Wizard, Export/Import JSON, system tray icon, single-instance mutex, and Start with Windows.

## Default Edge Map

| Edge | Default Action | Gesture |
| :--- | :--- | :--- |
| **Left Edge** | **Brightness** (`WmiSetBrightness` + live `Fn` sync + optional DDC/CI) | Slide **Up / Down** (or tap) |
| **Right Edge** | **Volume** (Core Audio COM, silent) | Slide **Up / Down** (or tap) |
| **Bottom Edge** | **Video Seek** (`←`/`→` ±5s by default) | Slide **Left / Right** (or tap) |
| **Top Edge** *(optional)* | **Play / Pause** *(configurable)* | Tap or Slide |

## Requirements

- **Windows 10 / 11** with a **Windows Precision Touchpad**
- **Python 3.11+** (only needed to run from source or build the `.exe`)

## Run from Source

```powershell
python main.py
```

Or double-click `CornerPad.vbs` to launch silently with no console window. Settings are automatically saved to `config.json` on first run (ignored by Git).

## Build Standalone Executable

```powershell
pip install -r requirements-dev.txt
python -m PyInstaller --noconfirm --clean CornerPadStudio.spec
```

The built executable will be placed in `dist\CornerPadStudio.exe`.

## Run Tests

```powershell
python -m unittest discover -s tests -v
```

## Project Structure

```text
cornerpad-git/
├── assets/
│   └── cornerpad.ico         # Multi-size application & tray icon
├── src/
│   ├── actions.py            # Brightness (WMI), seek, scroll, media, autostart
│   ├── calibration.py        # 3-step guided Edge Calibration Wizard
│   ├── config.py             # Dataclass config & presets (JSON)
│   ├── core_audio.py         # Silent Core Audio COM volume controller
│   ├── ddc_brightness.py     # Optional DDC/CI external monitor sync
│   ├── dial_sound.py         # 48 kHz stereo rotary tick synthesizer
│   ├── gestures.py           # Zone detection, palm rejection, disambiguation
│   ├── hud.py                # Optional non-activating floating HUD
│   ├── icon_gen.py           # Icon loader & fallback ICO generator
│   ├── mouse_blocker.py      # WH_MOUSE_LL edge cursor/click suppression
│   ├── single_instance.py    # Win32 single-instance mutex
│   ├── touchpad.py           # Raw Input HID Precision Touchpad listener
│   ├── tray.py               # Native Win32 system tray icon
│   └── ui.py                 # Tkinter settings studio UI
├── tests/
│   └── test_gestures.py      # Unit tests for gestures, config, audio, icon
├── CornerPad.vbs             # Windowless launcher (source mode)
├── CornerPadStudio.spec      # PyInstaller spec
├── LICENSE                   # PolyForm Noncommercial 1.0.0 (Copyright © 2026 Joel)
├── main.py                   # Entry point
├── README.md
└── requirements-dev.txt
```

## Pushing to GitHub

```powershell
cd cornerpad-git
git init
git add .
git commit -m "Initial commit: CornerPad Studio"
git branch -M main
git remote add origin https://github.com/<your-username>/<your-repo>.git
git push -u origin main
```

## License

**Copyright (c) 2026 Joel** — licensed under the [**PolyForm Noncommercial License 1.0.0**](LICENSE).

- **Source-available:** Anyone is free to view, use, study, modify, and share this software for **noncommercial purposes** (keeping the required copyright notice and license terms).
- **No commercial use or resale:** Nobody else may sell this software, bundle it in a paid product, or use it commercially without explicit written permission from **Joel**.
