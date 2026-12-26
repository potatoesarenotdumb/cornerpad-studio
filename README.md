# CornerPad Studio

![Platform](https://img.shields.io/badge/platform-Windows%2010%20%2F%2011-161C1A?style=flat-square&labelColor=121816&color=6FC3D8)
![Python](https://img.shields.io/badge/python-3.11%2B-161C1A?style=flat-square&labelColor=121816&color=6EC48C)
![Dependencies](https://img.shields.io/badge/runtime%20deps-zero-161C1A?style=flat-square&labelColor=121816&color=C47A4A)
![License](https://img.shields.io/badge/license-PolyForm%20Noncommercial%201.0.0-161C1A?style=flat-square&labelColor=121816&color=C47A4A)

**CornerPad Studio** turns the edges and corners of a **Windows Precision Touchpad** into quiet, tactile hardware dials for **brightness**, **silent volume**, **video seeking**, scrolling, tab switching, and media controls.

Built entirely in **pure Python** (`ctypes` + `tkinter` + Win32 APIs) with **zero external runtime dependencies** and a custom standalone `.exe` build. Developed and hardware-tested on the **ASUS TUF Gaming A15 (`FA506NFR`)** with the **`ELAN1203` (`04F3:307A`)** Precision Touchpad.

> **Copyright (c) 2026 Joel** — Source-available under the [**PolyForm Noncommercial License 1.0.0**](LICENSE). Free to view, use, study, modify, and share for noncommercial purposes. **No commercial use or resale allowed without written permission from Joel.**

---

## Features

### Touchpad & Gesture Engine
- **4 Independent Edge Zones:** Left, Right, Bottom, and optional Top edge strips — each with its own width/height, enabled toggle, invert toggle, and assignable action.
- **Hardware Palm Rejection:** Reads `USAGE_CONFIDENCE` (`0x47`) directly from Precision Touchpad HID button reports so accidental palm brushes on corners and edges are ignored.
- **Serial Multi-Finger Tracking:** Tracks `USAGE_SCAN_TIME` (`0x56`) and active contact IDs so 2-finger scroll/pinch gestures cancel cleanly and never leave `contact_count` stuck.
- **Smart Corner Disambiguation:** Starting in the **bottom-left** or **bottom-right** corner smoothly locks based on initial drag direction (vertical → side edge, horizontal → bottom edge).
- **Strict Zone Boundaries:** Dragging from an edge into the center immediately cancels the gesture and unfreezes the cursor — actions never keep firing in the middle of the trackpad.
- **Stale-Contact Failsafe:** Contacts that miss a lift event (e.g., sleep/wake or UAC prompt) automatically expire after `0.55s` so the pointer can never get stuck.
- **Cursor & Click Suppression:** Dedicated low-level `WH_MOUSE_LL` hook thread freezes pointer movement and clicks while sliding inside an active edge strip, ignores `LLMHF_INJECTED` events, preserves button-up pairing, and auto-releases after a `0.45s` lease.
- **Velocity Acceleration:** Gentle, predictable scaling — slow slides stay exact (`1×`), fast flicks scale smoothly (default cap `2.0×`).
- **Edge Taps:** Quick taps in the upper/lower (or left/right) half of an edge trigger single-step adjustments (configurable duration & toggle).

### Controls, Audio & Display
- **Brightness (no Windows flyout):** Coalescing persistent PowerShell WMI worker (`WmiSetBrightness`) with periodic idle `SYNC` so physical `Fn+F7/F8` key changes stay in sync, plus sleep/wake recovery.
- **Silent Volume (no Windows flyout):** Direct Windows Core Audio COM (`IAudioEndpointVolume`) control that adjusts master volume smoothly and auto-unmutes when turning volume up — completely silent, with no Windows 11 volume popup.
- **External Monitor Brightness (optional):** Best-effort DDC/CI brightness mirroring via `dxva2.dll`.
- **Warm Rotary Dial Sound:** 48 kHz stereo synthesized tactile ticks played via disk-backed WAVs (`SND_FILENAME | SND_ASYNC | SND_NODEFAULT`) with 2 ms lead-in / 28 ms tail pads and automatic cleanup of unused style files:
  - **Warm Felt** *(default)* — muted felt-piano / desk tap
  - **Bamboo Drop** — hollow marimba / kalimba droplet
  - **Brass Detent** — quiet watch / camera-ring detent
  - **Windows Click** — `Windows Navigation Start.wav`
- **Context Awareness:** Per-app profiles, excluded executables list (auto-pause for games), and fullscreen auto-pause with `250 ms` foreground lookup caching.

### Desktop Studio UI
- **Editorial Dark Theme:** Deep slate-forest (`#121816`), obsidian panels (`#161C1A`), parchment ink (`#F4E8D6`), quiet 1 px hairlines, Georgia serif title & focal readout, and **5 live-switchable accents** (`terracotta`, `copper`, `cyan`, `sage`, `cream`).
- **Live Edge Map & Rotary Dial Ring:** Real-time aligned touch indicator, narrow-strip label shortening, active-zone highlighting, and 24-tick rotating dial indicator — all dirty-state cached to skip idle redraws.
- **Custom Controls:** Capsule `MinimalToggle` switches, thin-track `MinimalSlider` controls with `IntVar`-safe snapping and debounced config writes (`180 ms`), pill tab switcher, and rounded pill buttons with pointer-inside-bounds checks.
- **Utilities:** 3-step guided **Edge Calibration Wizard**, Export/Import JSON profiles, Reset to defaults, native DPI-aware system tray icon, single-instance Win32 mutex, DWM dark rounded title bar, and optional **Launch with Windows** toggle.

---

## Default Edge Map

| Trackpad Edge | Default Size | Default Action | Gesture |
| :--- | :--- | :--- | :--- |
| **Left Edge** | `16%` width | **Brightness** (`WmiSetBrightness` + `Fn` sync) | Slide **Up / Down** (or tap) |
| **Right Edge** | `16%` width | **Volume** (Core Audio COM, silent) | Slide **Up / Down** (or tap) |
| **Bottom Edge** | `24%` height | **Video Seek** (`←` / `→` ±5s by default) | Slide **Left / Right** (or tap) |
| **Top Edge** *(disabled)* | `15%` height | **Play / Pause** *(configurable)* | Tap or Slide |

---

## Assignable Actions (11)

| ID | Label | Behavior |
| :--- | :--- | :--- |
| `brightness` | Brightness | Adjusts internal display brightness (and optional DDC/CI monitors) |
| `volume` | Volume | Silent master volume via Core Audio COM (auto-unmutes when raising) |
| `seek` | Video Seek | `←/→` (±5s), `J/L` (±10s), `Shift+←/→`, or custom keys |
| `scroll` | Scroll | Vertical or horizontal mouse wheel deltas |
| `tabs` | Switch Tabs | `Ctrl+Tab` / `Ctrl+Shift+Tab` |
| `media_play` | Play / Pause | `VK_MEDIA_PLAY_PAUSE` (tap-triggered) |
| `mute` | Mute Toggle | Silent Core Audio mute toggle (tap-triggered) |
| `media_track` | Prev / Next Track | `VK_MEDIA_PREV_TRACK` / `VK_MEDIA_NEXT_TRACK` |
| `alt_tab` | Alt + Tab | `Alt+Tab` / `Alt+Shift+Tab` |
| `task_view` | Task View (Win+Tab) | `Win+Tab` (tap-triggered) |
| `none` | Disabled | Leaves the edge inactive |

---

## Studio Tabs

| Tab | What You Customize |
| :--- | :--- |
| **Edge Map** | Live trackpad preview, rotating rotary dial ring, per-edge enable toggles, action dropdowns, and invert switches |
| **Feel** | Zone geometry sliders, velocity acceleration, vertical/horizontal slide step, brightness/volume/scroll steps, and video seek keys |
| **Profiles** | Per-app overrides with one-click presets (`chrome.exe`, `vlc.exe`, `code.exe`, `spotify.exe`) and custom executable entries |
| **Behavior** | Rotary dial sound voice/volume/test, optional HUD toggles (Brightness, Volume, Seek default OFF), HUD position/opacity/duration, accent palette, multi-finger ignore, cursor freeze, fullscreen auto-pause, DDC/CI sync, start minimized, and Launch with Windows |
| **Exclusions** | Foreground executable monitor, one-click exclude focused app, and custom exclusion list |

### Built-in App Profile Presets

| App | Bottom Edge Override | Seek Mode |
| :--- | :--- | :--- |
| `chrome.exe` | Video Seek | `J` / `L` (±10s) |
| `vlc.exe` | Video Seek | `←` / `→` (±5s) |
| `code.exe` | Switch Tabs | `←` / `→` |
| `spotify.exe` | Prev / Next Track | `←` / `→` |

---

## Requirements

- **OS:** Windows 10 or Windows 11 (x64)
- **Hardware:** Windows Precision Touchpad (tested on `ELAN1203`, `04F3:307A`)
- **Python:** 3.11+ *(only required to run from source or build the `.exe`)*
- **Runtime Dependencies:** None (pure Python standard library + Win32 `ctypes` + `tkinter`)

---

## Getting Started

### Clone the Repository

```powershell
git clone https://github.com/potatoesarenotdumb/cornerpad-studio.git
cd cornerpad-studio
```

### Run from Source

```powershell
python main.py
```

Or double-click `CornerPad.vbs` to launch silently with no console window. On first run, default settings are automatically written to `config.json` (excluded from Git).

### Build Standalone Executable

```powershell
pip install -r requirements-dev.txt
python -m PyInstaller --noconfirm --clean CornerPadStudio.spec
```

The standalone executable is created at `dist\CornerPadStudio.exe` (~14 MB, zero console window, embedded multi-size icon, `optimize=1`).

### Run Unit Tests

```powershell
python -m unittest discover -s tests -v
```

Covers all **17 unit tests**: independent zone widths, drag-from-center ignore, strict exit-to-center cancellation, palm rejection, bottom-corner disambiguation, stale-contact expiry, mouse suppression state, multi-finger cancel, top edge & media actions, fullscreen auto-pause, velocity acceleration, per-app profile overrides, DDC/CI safety, icon generation & calibration math, dial sound WAV synthesis & stale-file cleanup, config export/import roundtrip, and single-instance mutex.

---

## How It Works

1. **Raw Input Touchpad Listener (`src/touchpad.py`):** Registers a hidden top-level window with `RIDEV_INPUTSINK` on Usage Page `0x0D` / Usage `0x05`, parses `RAWHID` reports via `hid.dll`, extracts normalized `(x, y)`, `TIP_SWITCH` (`0x42`), `CONFIDENCE` (`0x47`), `CONTACT_ID` (`0x51`), `CONTACT_COUNT` (`0x54`), and `SCAN_TIME` (`0x56`), and listens to `WM_POWERBROADCAST` for sleep/wake recovery.
2. **Gesture Engine (`src/gestures.py`):** Validates palm confidence, prunes stale contacts, resolves bottom-corner overlaps, strictly cancels on zone exit, caches foreground window context (`250 ms`), applies gentle velocity acceleration, and dispatches actions.
3. **Mouse Blocker (`src/mouse_blocker.py`):** Dedicated `WH_MOUSE_LL` hook thread freezes pointer movement and clicks only while an uncancelled edge contact is active, with a `0.45s` lease failsafe and `LLMHF_INJECTED` bypass.
4. **System Actions (`src/actions.py`, `src/core_audio.py`, `src/ddc_brightness.py`):** Dispatches WMI brightness, silent Core Audio COM volume/mute, optional DDC/CI external monitor brightness, and `SendInput` keyboard/wheel events.
5. **Dial Sound (`src/dial_sound.py`):** Synthesizes 48 kHz stereo PCM WAV ticks for the selected voice and plays them asynchronously via `winsound.PlaySound`.

---

## Troubleshooting & Notes

- **Swipes cancel too easily near the edge:** Try widening the zones to `14%–16%` (left/right) and `18%–22%` (bottom) in **Feel → Zone Geometry**, or run **Calibrate**.
- **Native Windows 11 brightness flyout:** Windows 11 exposes no public Win32/WinRT API or `SendInput` virtual key to summon its native brightness flyout (only hardware EC/ACPI hotkeys or signed HID Consumer Control reports do). CornerPad leaves the brightness bar off by default; you can optionally enable CornerPad's own minimal bar under **Behavior → On-Screen Display**.
- **No dial sound heard:** Confirm the audio output isn't muted, then press **Test** under **Behavior → Rotary Dial Sound** or switch voices (`Warm Felt`, `Bamboo Drop`, `Brass Detent`, `Windows Click`).
- **Second launch brings existing window forward:** Enforced intentionally by `Local\CornerPadStudio_SingleInstance` so two instances never fight over the `WH_MOUSE_LL` hook.

---

## Project Structure

```text
cornerpad-studio/
├── assets/
│   └── cornerpad.ico         # 7-size (16–256 px) app & tray icon
├── src/
│   ├── actions.py            # WMI brightness worker + Fn sync, SendInput, autostart
│   ├── calibration.py        # 3-step guided Edge Calibration Wizard
│   ├── config.py             # CornerPadConfig dataclass, defaults & app presets
│   ├── core_audio.py         # Silent Core Audio COM volume/mute controller
│   ├── ddc_brightness.py     # Optional DDC/CI external monitor brightness (dxva2.dll)
│   ├── dial_sound.py         # 48 kHz stereo rotary tick synthesizer & stale cleanup
│   ├── gestures.py           # Zone detection, palm rejection, corner disambiguation
│   ├── hud.py                # Optional non-activating dark HUD pill
│   ├── icon_gen.py           # Custom icon loader & fallback ICO generator
│   ├── mouse_blocker.py      # Dedicated WH_MOUSE_LL edge cursor/click suppression
│   ├── single_instance.py    # Win32 single-instance mutex & window restore
│   ├── touchpad.py           # Raw Input HID Precision Touchpad listener
│   ├── tray.py               # Native Shell_NotifyIconW system tray icon
│   └── ui.py                 # CornerPad Studio desktop UI (tkinter)
├── tests/
│   └── test_gestures.py      # 17 unit tests
├── .gitignore                # Ignores __pycache__, build, dist, config.json, ticks
├── CornerPad.vbs             # Windowless launcher (source mode)
├── CornerPadStudio.spec      # PyInstaller spec (optimize=1, dev excludes)
├── LICENSE                   # PolyForm Noncommercial 1.0.0 (Copyright © 2026 Joel)
├── main.py                   # Entry point
├── README.md
└── requirements-dev.txt      # Build-time dependency (pyinstaller>=6.0)
```

---

## License

```text
PolyForm Noncommercial License 1.0.0
https://polyformproject.org/licenses/noncommercial/1.0.0

Required Notice: Copyright (c) 2026 Joel — CornerPad Studio (https://github.com/potatoesarenotdumb/cornerpad-studio)
```

**CornerPad Studio** is **copyrighted by Joel (2026)** and published as **source-available** software under the [**PolyForm Noncommercial License 1.0.0**](LICENSE).

### Permitted
- **View, study, and learn** from the full source code.
- **Use** the software for personal, hobby, research, educational, or other noncommercial purposes.
- **Modify and share** copies or derivative works for noncommercial purposes, provided every copy includes the **Required Notice** above and the license terms/URL.

### Not Permitted (without written permission from Joel)
- **Selling** this software, forks, binaries, or modified versions.
- **Bundling or redistributing** it inside a paid or commercial product/service.
- **Any commercial use** by individuals or businesses outside the noncommercial exceptions listed in the license.

### Disclaimer
As far as the law allows, the software is provided **"as is"**, without warranty or condition, and the licensor is not liable for any damages arising from its use.

See the full legally binding license text in [**LICENSE**](LICENSE).
