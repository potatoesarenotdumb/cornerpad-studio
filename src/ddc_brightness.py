import ctypes
from ctypes import wintypes

user32 = ctypes.windll.user32
try:
    dxva2 = ctypes.windll.dxva2
except Exception:
    dxva2 = None

PHYSICAL_MONITOR_DESCRIPTION_SIZE = 128


class RECT(ctypes.Structure):
    _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG), ("right", wintypes.LONG), ("bottom", wintypes.LONG)]


class PHYSICAL_MONITOR(ctypes.Structure):
    _fields_ = [
        ("hPhysicalMonitor", wintypes.HANDLE),
        ("szPhysicalMonitorDescription", wintypes.WCHAR * PHYSICAL_MONITOR_DESCRIPTION_SIZE),
    ]


MONITORENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(RECT), wintypes.LPARAM)


class DdcBrightnessController:
    """Best-effort DDC/CI brightness control for external desktop monitors via dxva2.dll."""

    def count_monitors(self) -> int:
        if not dxva2:
            return 0
        count = 0

        def _cb(hmon: int, _hdc: int, _rect: object, _lparam: int) -> bool:
            nonlocal count
            n = wintypes.DWORD(0)
            if dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR(hmon, ctypes.byref(n)):
                count += int(n.value)
            return True

        cb = MONITORENUMPROC(_cb)
        user32.EnumDisplayMonitors(None, None, cb, 0)
        return count

    def set_all_percent(self, target_pct: int) -> int:
        """Sets DDC/CI brightness on all external monitors supporting VCP 0x10. Returns updated count."""
        if not dxva2:
            return 0
        pct = max(0, min(100, int(target_pct)))
        updated = 0

        def _cb(hmon: int, _hdc: int, _rect: object, _lparam: int) -> bool:
            nonlocal updated
            n = wintypes.DWORD(0)
            if not dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR(hmon, ctypes.byref(n)) or n.value == 0:
                return True
            mons = (PHYSICAL_MONITOR * n.value)()
            if not dxva2.GetPhysicalMonitorsFromHMONITOR(hmon, n.value, mons):
                return True
            try:
                for mon in mons:
                    lo = wintypes.DWORD(0)
                    cur = wintypes.DWORD(0)
                    hi = wintypes.DWORD(0)
                    if dxva2.GetMonitorBrightness(mon.hPhysicalMonitor, ctypes.byref(lo), ctypes.byref(cur), ctypes.byref(hi)):
                        span = max(1, int(hi.value) - int(lo.value))
                        val = int(lo.value) + int(round((pct / 100.0) * span))
                        if dxva2.SetMonitorBrightness(mon.hPhysicalMonitor, val):
                            updated += 1
            finally:
                dxva2.DestroyPhysicalMonitors(n.value, mons)
            return True

        cb = MONITORENUMPROC(_cb)
        user32.EnumDisplayMonitors(None, None, cb, 0)
        return updated


def get_external_monitor_count() -> int:
    return DdcBrightnessController().count_monitors()
