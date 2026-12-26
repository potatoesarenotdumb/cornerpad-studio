import ctypes
import os
import subprocess
import sys
import threading
import time
import winreg
from ctypes import wintypes
from typing import Callable, Optional

from .core_audio import CoreAudioVolumeController
from .ddc_brightness import DdcBrightnessController
from .dial_sound import DialSoundPlayer

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_HWHEEL = 0x01000

VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12   # Alt
VK_LWIN = 0x5B
VK_TAB = 0x09
VK_VOLUME_MUTE = 0xAD
VK_VOLUME_DOWN = 0xAE
VK_VOLUME_UP = 0xAF
VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PREV_TRACK = 0xB1
VK_MEDIA_PLAY_PAUSE = 0xB3
VK_LEFT = 0x25
VK_RIGHT = 0x27
VK_J = 0x4A
VK_L = 0x4C

MONITOR_DEFAULTTONEAREST = 2

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
AUTOSTART_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
AUTOSTART_VALUE_NAME = "CornerPad"


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class INPUT_UNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", INPUT_UNION)]


def _char_to_vk(ch: str) -> int:
    if not ch:
        return 0
    s = ch.strip().lower()
    special = {
        "left": VK_LEFT,
        "right": VK_RIGHT,
        "space": 0x20,
        "tab": VK_TAB,
        "comma": 0xBC,
        "period": 0xBE,
    }
    if s in special:
        return special[s]
    vk = user32.VkKeyScanW(ord(s[0])) & 0xFF
    return vk if vk != 0xFF else 0


def _send_vk(vk: int, count: int = 1, mods: tuple[int, ...] = ()) -> None:
    if vk == 0 or count <= 0:
        return
    seq: list[tuple[int, int]] = []
    for _ in range(count):
        for m in mods:
            seq.append((m, 0))
        seq.append((vk, 0))
        seq.append((vk, KEYEVENTF_KEYUP))
        for m in reversed(mods):
            seq.append((m, KEYEVENTF_KEYUP))

    events = (INPUT * len(seq))()
    for i, (code, flags) in enumerate(seq):
        ev = events[i]
        ev.type = INPUT_KEYBOARD
        ev.u.ki.wVk = code
        ev.u.ki.dwFlags = flags
    user32.SendInput(len(seq), events, ctypes.sizeof(INPUT))


def _send_scroll(delta: int, horizontal: bool = False) -> None:
    ev = INPUT()
    ev.type = INPUT_MOUSE
    ev.u.mi.mouseData = ctypes.c_uint32(delta).value
    ev.u.mi.dwFlags = MOUSEEVENTF_HWHEEL if horizontal else MOUSEEVENTF_WHEEL
    user32.SendInput(1, ctypes.byref(ev), ctypes.sizeof(INPUT))


class RECT(ctypes.Structure):
    _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG), ("right", wintypes.LONG), ("bottom", wintypes.LONG)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", RECT), ("rcWork", RECT), ("dwFlags", wintypes.DWORD)]


def is_foreground_fullscreen() -> bool:
    """Returns True when the foreground window covers its entire monitor (excluding shell/desktop)."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return False
    cls_buf = ctypes.create_unicode_buffer(128)
    user32.GetClassNameW(hwnd, cls_buf, len(cls_buf))
    if cls_buf.value in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
        return False
    win_rect = RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(win_rect)):
        return False
    hmon = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
    if not hmon:
        return False
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(MONITORINFO)
    if not user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
        return False
    mr = mi.rcMonitor
    return (
        win_rect.left <= mr.left
        and win_rect.top <= mr.top
        and win_rect.right >= mr.right
        and win_rect.bottom >= mr.bottom
    )


def get_foreground_exe() -> Optional[str]:
    """Returns lowercase executable basename of the active Windows foreground app."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return None
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not handle:
        return None
    try:
        buf = ctypes.create_unicode_buffer(512)
        sz = wintypes.DWORD(len(buf))
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(sz)):
            return os.path.basename(buf.value).lower()
    finally:
        kernel32.CloseHandle(handle)
    return None


def get_vbs_launcher_path() -> str:
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "CornerPad.vbs")


def is_autostart_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_REG_PATH, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, AUTOSTART_VALUE_NAME)
            return True
    except OSError:
        return False


def set_autostart(enabled: bool) -> None:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            if getattr(sys, "frozen", False):
                cmd = f'"{os.path.abspath(sys.executable)}"'
            else:
                vbs = get_vbs_launcher_path()
                cmd = f'wscript.exe "{vbs}"'
            winreg.SetValueEx(key, AUTOSTART_VALUE_NAME, 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(key, AUTOSTART_VALUE_NAME)
            except FileNotFoundError:
                pass


class BrightnessController:
    """
    Zero-backlog coalescing WMI worker for instant, lag-free brightness control.
    Also syncs live brightness changes made with physical Fn+F7/F8 keys so CornerPad
    never drifts out of sync with Windows.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._event = threading.Event()
        self._stop = False
        self._proc: Optional[subprocess.Popen[str]] = None
        self._current: int = 50
        self._pending_target: Optional[int] = None
        self._last_write: float = 0.0
        self._last_sync: float = 0.0
        self._start_worker()
        self._sender = threading.Thread(target=self._flush_loop, name="CornerPad-Brightness", daemon=True)
        self._sender.start()
        self._reader = threading.Thread(target=self._read_loop, name="CornerPad-BrightnessSync", daemon=True)
        self._reader.start()

    def _start_worker(self) -> None:
        old = self._proc
        if old and old.poll() is None:
            try:
                old.terminate()
            except Exception:
                pass
        script = (
            "$b = Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods; "
            "$g = Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightness; "
            "if ($g) { [Console]::Out.WriteLine('SYNC:' + $g.CurrentBrightness); [Console]::Out.Flush() } "
            "else { [Console]::Out.WriteLine('SYNC:50'); [Console]::Out.Flush() }; "
            "while (($line = [Console]::In.ReadLine()) -ne $null) { "
            "  if ($line -eq 'EXIT') { break }; "
            "  if ($line -eq 'SYNC') { "
            "    $cur = (Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightness).CurrentBrightness; "
            "    if ($cur -ne $null) { [Console]::Out.WriteLine('SYNC:' + $cur); [Console]::Out.Flush() }; "
            "  } else { "
            "    $val = [int]$line; "
            "    if ($val -lt 0) { $val = 0 }; if ($val -gt 100) { $val = 100 }; "
            "    if ($b) { $b.WmiSetBrightness(0, $val) | Out-Null }; "
            "  } "
            "}"
        )
        try:
            self._proc = subprocess.Popen(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", script],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            if self._proc.stdout:
                line = self._proc.stdout.readline().strip()
                if line.startswith("SYNC:") and line[5:].isdigit():
                    self._current = max(0, min(100, int(line[5:])))
                    self._last_sync = time.monotonic()
        except Exception:
            self._proc = None

    def _read_loop(self) -> None:
        while not self._stop:
            proc = self._proc
            if not proc or proc.poll() is not None or not proc.stdout:
                time.sleep(0.5)
                continue
            try:
                line = proc.stdout.readline()
                if not line:
                    time.sleep(0.2)
                    continue
                text = line.strip()
                if text.startswith("SYNC:") and text[5:].isdigit():
                    val = max(0, min(100, int(text[5:])))
                    with self._lock:
                        # Only accept external sync when not mid-drag
                        if self._pending_target is None and (time.monotonic() - self._last_write > 0.6):
                            self._current = val
                        self._last_sync = time.monotonic()
            except Exception:
                time.sleep(0.3)

    def _flush_loop(self) -> None:
        while not self._stop:
            self._event.wait(timeout=4.0)
            self._event.clear()
            with self._lock:
                target = self._pending_target
                self._pending_target = None
                proc = self._proc
                need_sync = (
                    target is None
                    and (time.monotonic() - self._last_write > 4.0)
                    and (time.monotonic() - self._last_sync > 4.0)
                )
            if not proc or proc.poll() is not None:
                with self._lock:
                    self._start_worker()
                continue
            if target is not None and proc.stdin:
                try:
                    proc.stdin.write(f"{target}\n")
                    proc.stdin.flush()
                except Exception:
                    pass
            elif need_sync and proc.stdin:
                try:
                    proc.stdin.write("SYNC\n")
                    proc.stdin.flush()
                except Exception:
                    pass

    def resync(self) -> None:
        """Forces worker reconnection / brightness re-read after sleep/wake."""
        with self._lock:
            self._last_write = 0.0
            self._last_sync = 0.0
        self._event.set()

    def get_brightness(self) -> int:
        with self._lock:
            return self._current

    def adjust(self, delta: int) -> int:
        with self._lock:
            target = max(0, min(100, self._current + delta))
            self._current = target
            self._pending_target = target
            self._last_write = time.monotonic()
        self._event.set()
        return target

    def close(self) -> None:
        self._stop = True
        self._event.set()
        with self._lock:
            if self._proc and self._proc.poll() is None:
                try:
                    if self._proc.stdin:
                        self._proc.stdin.write("EXIT\n")
                        self._proc.stdin.flush()
                    self._proc.terminate()
                except Exception:
                    pass
            self._proc = None


class SystemActions:
    """Dispatches brightness, volume, seek, scroll, and tab-switch actions with HUD callback."""

    def __init__(self, on_hud: Optional[Callable[[str, str, Optional[int]], None]] = None) -> None:
        self.brightness = BrightnessController()
        self.core_audio = CoreAudioVolumeController()
        self.ddc = DdcBrightnessController()
        self.dial_sound = DialSoundPlayer()
        self.sync_external_monitors = False
        self._on_hud = on_hud

    def change_brightness(self, direction: int, step: int = 5) -> int:
        val = self.brightness.adjust(direction * abs(step))
        self.dial_sound.play("brightness", direction)
        if self.sync_external_monitors:
            threading.Thread(target=self.ddc.set_all_percent, args=(val,), daemon=True).start()
        if self._on_hud:
            self._on_hud("BRIGHTNESS", f"Brightness  {val}%", val)
        return val

    def change_volume(self, direction: int, steps: int = 1) -> None:
        # Use Core Audio COM API directly — changes volume smoothly with NO Windows flyout!
        delta_pct = (1 if direction > 0 else -1) * max(1, steps) * 2
        new_vol = self.core_audio.adjust_percent(delta_pct)
        if new_vol is None:
            vk = VK_VOLUME_UP if direction > 0 else VK_VOLUME_DOWN
            _send_vk(vk, max(1, steps))
        self.dial_sound.play("volume", direction)
        if self._on_hud:
            if new_vol is not None:
                self._on_hud("VOLUME", f"Volume  {new_vol}%", new_vol)
            else:
                arrow = "▲" if direction > 0 else "▼"
                self._on_hud("VOLUME", f"Volume {arrow}", None)

    def seek(
        self,
        direction: int,
        mode: str = "arrows",
        custom_back: str = "j",
        custom_fwd: str = "l",
    ) -> None:
        if mode == "jl":
            vk = VK_L if direction > 0 else VK_J
            mods: tuple[int, ...] = ()
            label = "+10s  ▶▶" if direction > 0 else "◀◀  -10s"
        elif mode == "shift_arrows":
            vk = VK_RIGHT if direction > 0 else VK_LEFT
            mods = (VK_SHIFT,)
            label = "Seek  ▶▶" if direction > 0 else "◀◀  Seek"
        elif mode == "custom":
            key_name = custom_fwd if direction > 0 else custom_back
            vk = _char_to_vk(key_name)
            mods = ()
            label = f"Seek ({key_name.upper()})"
        else:
            vk = VK_RIGHT if direction > 0 else VK_LEFT
            mods = ()
            label = "+5s  ▶▶" if direction > 0 else "◀◀  -5s"
        _send_vk(vk, 1, mods=mods)
        self.dial_sound.play("seek", direction)
        if self._on_hud:
            self._on_hud("SEEK", f"Seek  {label}", None)

    def scroll(self, direction: int, amount: int = 120, horizontal: bool = False) -> None:
        _send_scroll(direction * abs(amount), horizontal=horizontal)
        self.dial_sound.play("generic", direction)
        if self._on_hud:
            lbl = ("▶" if direction > 0 else "◀") if horizontal else ("▲" if direction > 0 else "▼")
            self._on_hud("SCROLL", f"Scroll {lbl}", None)

    def switch_tab(self, direction: int) -> None:
        mods = (VK_CONTROL,) if direction > 0 else (VK_CONTROL, VK_SHIFT)
        _send_vk(VK_TAB, 1, mods=mods)
        self.dial_sound.play("generic", direction)
        if self._on_hud:
            self._on_hud("TABS", "Next Tab ▶" if direction > 0 else "◀ Prev Tab", None)

    def media_play_pause(self) -> None:
        _send_vk(VK_MEDIA_PLAY_PAUSE, 1)
        self.dial_sound.play("generic", 1)
        if self._on_hud:
            self._on_hud("MEDIA", "Play / Pause", None)

    def mute_toggle(self) -> None:
        muted = self.core_audio.toggle_mute()
        if muted is None:
            _send_vk(VK_VOLUME_MUTE, 1)
        self.dial_sound.play("volume", -1)
        if self._on_hud:
            self._on_hud("VOLUME", "Muted" if muted else "Unmuted", None)

    def media_track(self, direction: int) -> None:
        vk = VK_MEDIA_NEXT_TRACK if direction > 0 else VK_MEDIA_PREV_TRACK
        _send_vk(vk, 1)
        self.dial_sound.play("seek", direction)
        if self._on_hud:
            self._on_hud("MEDIA", "Next Track ⏭" if direction > 0 else "⏮ Prev Track", None)

    def alt_tab(self, direction: int) -> None:
        mods = (VK_MENU,) if direction > 0 else (VK_MENU, VK_SHIFT)
        _send_vk(VK_TAB, 1, mods=mods)
        if self._on_hud:
            self._on_hud("TABS", "Alt+Tab ▶" if direction > 0 else "◀ Alt+Tab", None)

    def task_view(self) -> None:
        _send_vk(VK_TAB, 1, mods=(VK_LWIN,))
        if self._on_hud:
            self._on_hud("TABS", "Task View", None)

    def close(self) -> None:
        self.brightness.close()
