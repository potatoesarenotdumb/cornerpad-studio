import ctypes
import queue
import threading
import time
from ctypes import wintypes
from dataclasses import dataclass
from typing import Callable, Optional

user32 = ctypes.windll.user32
hid = ctypes.windll.hid
kernel32 = ctypes.windll.kernel32

WM_INPUT = 0x00FF
WM_POWERBROADCAST = 0x0218
PBT_APMRESUMESUSPEND = 0x0007
PBT_APMRESUMEAUTOMATIC = 0x0012
WM_DESTROY = 0x0002
WM_QUIT = 0x0012
WM_APP = 0x8000
WM_STOP_LOOP = WM_APP + 42

RIM_TYPEHID = 2
RID_INPUT = 0x10000003
RIDEV_INPUTSINK = 0x00000100
RIDI_PREPARSEDDATA = 0x20000005
RIDI_DEVICEINFO = 0x2000000B

HIDP_INPUT = 0
HIDP_STATUS_SUCCESS = 0x00110000

USAGE_PAGE_DIGITIZER = 0x0D
USAGE_PAGE_GENERIC = 0x01
USAGE_TOUCHPAD = 0x05
USAGE_FINGER = 0x22
USAGE_TIP_SWITCH = 0x42
USAGE_CONFIDENCE = 0x47
USAGE_CONTACT_ID = 0x51
USAGE_CONTACT_COUNT = 0x54
USAGE_SCAN_TIME = 0x56
USAGE_X = 0x30
USAGE_Y = 0x31

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.CreateWindowExW.restype = wintypes.HWND
user32.RegisterClassW.argtypes = [ctypes.c_void_p]
user32.GetMessageW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.GetRawInputData.argtypes = [wintypes.HANDLE, wintypes.UINT, ctypes.c_void_p, ctypes.POINTER(wintypes.UINT), wintypes.UINT]
user32.GetRawInputDeviceInfoW.argtypes = [wintypes.HANDLE, wintypes.UINT, ctypes.c_void_p, ctypes.POINTER(wintypes.UINT)]
user32.RegisterRawInputDevices.argtypes = [ctypes.c_void_p, wintypes.UINT, wintypes.UINT]
user32.RegisterRawInputDevices.restype = wintypes.BOOL
hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
hid.HidP_GetCaps.restype = wintypes.ULONG
hid.HidP_GetButtonCaps.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(wintypes.USHORT), ctypes.c_void_p]
hid.HidP_GetButtonCaps.restype = wintypes.ULONG
hid.HidP_GetValueCaps.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(wintypes.USHORT), ctypes.c_void_p]
hid.HidP_GetValueCaps.restype = wintypes.ULONG
hid.HidP_GetUsageValue.argtypes = [
    ctypes.c_int, wintypes.USHORT, wintypes.USHORT, wintypes.USHORT,
    ctypes.POINTER(wintypes.ULONG), ctypes.c_void_p, ctypes.c_void_p, wintypes.ULONG,
]
hid.HidP_GetUsageValue.restype = wintypes.ULONG
hid.HidP_GetUsages.argtypes = [
    ctypes.c_int, wintypes.USHORT, wintypes.USHORT, ctypes.POINTER(wintypes.USHORT),
    ctypes.POINTER(wintypes.ULONG), ctypes.c_void_p, ctypes.c_void_p, wintypes.ULONG,
]
hid.HidP_GetUsages.restype = wintypes.ULONG


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
    ]


class RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [
        ("usUsagePage", wintypes.USHORT),
        ("usUsage", wintypes.USHORT),
        ("dwFlags", wintypes.DWORD),
        ("hwndTarget", wintypes.HWND),
    ]


class RAWINPUTHEADER(ctypes.Structure):
    _fields_ = [
        ("dwType", wintypes.DWORD),
        ("dwSize", wintypes.DWORD),
        ("hDevice", wintypes.HANDLE),
        ("wParam", wintypes.WPARAM),
    ]


class RAWINPUTDEVICELIST(ctypes.Structure):
    _fields_ = [("hDevice", wintypes.HANDLE), ("dwType", wintypes.DWORD)]


class RID_DEVICE_INFO_MOUSE(ctypes.Structure):
    _fields_ = [
        ("dwId", wintypes.DWORD),
        ("dwNumberOfButtons", wintypes.DWORD),
        ("dwSampleRate", wintypes.DWORD),
        ("fHasHorizontalWheel", wintypes.BOOL),
    ]


class RID_DEVICE_INFO_KEYBOARD(ctypes.Structure):
    _fields_ = [
        ("dwType", wintypes.DWORD),
        ("dwSubType", wintypes.DWORD),
        ("dwKeyboardMode", wintypes.DWORD),
        ("dwNumberOfFunctionKeys", wintypes.DWORD),
        ("dwNumberOfIndicators", wintypes.DWORD),
        ("dwNumberOfKeysTotal", wintypes.DWORD),
    ]


class RID_DEVICE_INFO_HID(ctypes.Structure):
    _fields_ = [
        ("dwVendorId", wintypes.DWORD),
        ("dwProductId", wintypes.DWORD),
        ("dwVersionNumber", wintypes.DWORD),
        ("usUsagePage", wintypes.USHORT),
        ("usUsage", wintypes.USHORT),
    ]


class RID_DEVICE_INFO_UNION(ctypes.Union):
    _fields_ = [
        ("mouse", RID_DEVICE_INFO_MOUSE),
        ("keyboard", RID_DEVICE_INFO_KEYBOARD),
        ("hid", RID_DEVICE_INFO_HID),
    ]


class RID_DEVICE_INFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("dwType", wintypes.DWORD),
        ("u", RID_DEVICE_INFO_UNION),
    ]


class HIDP_CAPS(ctypes.Structure):
    _fields_ = [
        ("Usage", wintypes.USHORT),
        ("UsagePage", wintypes.USHORT),
        ("InputReportByteLength", wintypes.USHORT),
        ("OutputReportByteLength", wintypes.USHORT),
        ("FeatureReportByteLength", wintypes.USHORT),
        ("Reserved", wintypes.USHORT * 17),
        ("NumberLinkCollectionNodes", wintypes.USHORT),
        ("NumberInputButtonCaps", wintypes.USHORT),
        ("NumberInputValueCaps", wintypes.USHORT),
        ("NumberInputDataIndices", wintypes.USHORT),
        ("NumberOutputButtonCaps", wintypes.USHORT),
        ("NumberOutputValueCaps", wintypes.USHORT),
        ("NumberOutputDataIndices", wintypes.USHORT),
        ("NumberFeatureButtonCaps", wintypes.USHORT),
        ("NumberFeatureValueCaps", wintypes.USHORT),
        ("NumberFeatureDataIndices", wintypes.USHORT),
    ]


class HIDP_VALUE_CAPS_RANGE(ctypes.Structure):
    _fields_ = [
        ("UsageMin", wintypes.USHORT), ("UsageMax", wintypes.USHORT),
        ("StringMin", wintypes.USHORT), ("StringMax", wintypes.USHORT),
        ("DesignatorMin", wintypes.USHORT), ("DesignatorMax", wintypes.USHORT),
        ("DataIndexMin", wintypes.USHORT), ("DataIndexMax", wintypes.USHORT),
    ]


class HIDP_VALUE_CAPS_NOTRANGE(ctypes.Structure):
    _fields_ = [
        ("Usage", wintypes.USHORT), ("Reserved1", wintypes.USHORT),
        ("StringIndex", wintypes.USHORT), ("Reserved2", wintypes.USHORT),
        ("DesignatorIndex", wintypes.USHORT), ("Reserved3", wintypes.USHORT),
        ("DataIndex", wintypes.USHORT), ("Reserved4", wintypes.USHORT),
    ]


class HIDP_VALUE_CAPS_U(ctypes.Union):
    _fields_ = [("Range", HIDP_VALUE_CAPS_RANGE), ("NotRange", HIDP_VALUE_CAPS_NOTRANGE)]


class HIDP_VALUE_CAPS(ctypes.Structure):
    _fields_ = [
        ("UsagePage", wintypes.USHORT), ("ReportID", ctypes.c_ubyte), ("IsAlias", ctypes.c_ubyte),
        ("BitField", wintypes.USHORT), ("LinkCollection", wintypes.USHORT),
        ("LinkUsage", wintypes.USHORT), ("LinkUsagePage", wintypes.USHORT),
        ("IsRange", ctypes.c_ubyte), ("IsStringRange", ctypes.c_ubyte),
        ("IsDesignatorRange", ctypes.c_ubyte), ("IsAbsolute", ctypes.c_ubyte),
        ("HasNull", ctypes.c_ubyte), ("Reserved", ctypes.c_ubyte),
        ("BitSize", wintypes.USHORT), ("ReportCount", wintypes.USHORT),
        ("Reserved2", wintypes.USHORT * 5), ("UnitsExp", wintypes.ULONG), ("Units", wintypes.ULONG),
        ("LogicalMin", wintypes.LONG), ("LogicalMax", wintypes.LONG),
        ("PhysicalMin", wintypes.LONG), ("PhysicalMax", wintypes.LONG),
        ("u", HIDP_VALUE_CAPS_U),
    ]


class HIDP_BUTTON_CAPS(ctypes.Structure):
    _fields_ = [
        ("UsagePage", wintypes.USHORT), ("ReportID", ctypes.c_ubyte), ("IsAlias", ctypes.c_ubyte),
        ("BitField", wintypes.USHORT), ("LinkCollection", wintypes.USHORT),
        ("LinkUsage", wintypes.USHORT), ("LinkUsagePage", wintypes.USHORT),
        ("IsRange", ctypes.c_ubyte), ("IsStringRange", ctypes.c_ubyte),
        ("IsDesignatorRange", ctypes.c_ubyte), ("IsAbsolute", ctypes.c_ubyte),
        ("Reserved", wintypes.ULONG * 10),
        ("u", HIDP_VALUE_CAPS_U),
    ]


@dataclass
class TouchSample:
    contact_id: int
    x: float           # normalized 0.0 (left) .. 1.0 (right)
    y: float           # normalized 0.0 (top) .. 1.0 (bottom)
    tip_down: bool
    contact_count: int
    timestamp: float
    confidence: bool = True


@dataclass
class TouchpadDeviceCaps:
    vid: int
    pid: int
    preparsed_data: ctypes.Array
    x_min: int
    x_max: int
    y_min: int
    y_max: int
    finger_links: list[int]
    has_confidence: bool = False


def discover_touchpad_info() -> Optional[dict]:
    """Quick helper to verify a Windows Precision Touchpad is present and return ranges."""
    n = wintypes.UINT(0)
    user32.GetRawInputDeviceList(None, ctypes.byref(n), ctypes.sizeof(RAWINPUTDEVICELIST))
    if n.value == 0:
        return None
    lst = (RAWINPUTDEVICELIST * n.value)()
    user32.GetRawInputDeviceList(lst, ctypes.byref(n), ctypes.sizeof(RAWINPUTDEVICELIST))
    for d in lst:
        if d.dwType != RIM_TYPEHID:
            continue
        info = RID_DEVICE_INFO()
        info.cbSize = ctypes.sizeof(RID_DEVICE_INFO)
        sz = wintypes.UINT(info.cbSize)
        if user32.GetRawInputDeviceInfoW(d.hDevice, RIDI_DEVICEINFO, ctypes.byref(info), ctypes.byref(sz)) <= 0:
            continue
        if info.u.hid.usUsagePage != USAGE_PAGE_DIGITIZER or info.u.hid.usUsage != USAGE_TOUCHPAD:
            continue
        caps = _load_device_caps(d.hDevice, info.u.hid.dwVendorId, info.u.hid.dwProductId)
        if caps:
            return {
                "vid": f"{caps.vid:#06x}",
                "pid": f"{caps.pid:#06x}",
                "x_range": (caps.x_min, caps.x_max),
                "y_range": (caps.y_min, caps.y_max),
                "finger_links": caps.finger_links,
            }
    return None


def _load_device_caps(h_device: int, vid: int, pid: int) -> Optional[TouchpadDeviceCaps]:
    psz = wintypes.UINT(0)
    user32.GetRawInputDeviceInfoW(h_device, RIDI_PREPARSEDDATA, None, ctypes.byref(psz))
    if psz.value == 0:
        return None
    pp = (ctypes.c_byte * psz.value)()
    if user32.GetRawInputDeviceInfoW(h_device, RIDI_PREPARSEDDATA, pp, ctypes.byref(psz)) <= 0:
        return None

    caps = HIDP_CAPS()
    if hid.HidP_GetCaps(pp, ctypes.byref(caps)) != HIDP_STATUS_SUCCESS:
        return None

    vlen = wintypes.USHORT(caps.NumberInputValueCaps)
    vcaps = (HIDP_VALUE_CAPS * vlen.value)()
    if hid.HidP_GetValueCaps(HIDP_INPUT, vcaps, ctypes.byref(vlen), pp) != HIDP_STATUS_SUCCESS:
        return None

    x_min, x_max = 0, 1000
    y_min, y_max = 0, 1000
    finger_links: list[int] = []
    for vc in vcaps:
        usage = vc.u.Range.UsageMin if vc.IsRange else vc.u.NotRange.Usage
        if vc.LinkUsagePage == USAGE_PAGE_DIGITIZER and vc.LinkUsage == USAGE_FINGER:
            if vc.LinkCollection not in finger_links:
                finger_links.append(vc.LinkCollection)
            if vc.UsagePage == USAGE_PAGE_GENERIC and usage == USAGE_X:
                x_min, x_max = vc.LogicalMin, max(vc.LogicalMin + 1, vc.LogicalMax)
            elif vc.UsagePage == USAGE_PAGE_GENERIC and usage == USAGE_Y:
                y_min, y_max = vc.LogicalMin, max(vc.LogicalMin + 1, vc.LogicalMax)

    if not finger_links:
        finger_links = [1]

    has_confidence = False
    if caps.NumberInputButtonCaps > 0:
        blen = wintypes.USHORT(caps.NumberInputButtonCaps)
        bcaps = (HIDP_BUTTON_CAPS * blen.value)()
        if hid.HidP_GetButtonCaps(HIDP_INPUT, bcaps, ctypes.byref(blen), pp) == HIDP_STATUS_SUCCESS:
            for bc in bcaps:
                u = bc.u.Range.UsageMin if bc.IsRange else bc.u.NotRange.Usage
                if bc.UsagePage == USAGE_PAGE_DIGITIZER and u == USAGE_CONFIDENCE:
                    has_confidence = True
                    break

    return TouchpadDeviceCaps(
        vid=vid,
        pid=pid,
        preparsed_data=pp,
        x_min=x_min,
        x_max=x_max,
        y_min=y_min,
        y_max=y_max,
        finger_links=finger_links,
        has_confidence=has_confidence,
    )


class PrecisionTouchpadListener:
    """Listens to raw Windows Precision Touchpad HID reports on a background thread."""

    def __init__(
        self,
        on_sample: Callable[[TouchSample], None],
        on_status: Optional[Callable[[str], None]] = None,
        on_resume: Optional[Callable[[], None]] = None,
    ):
        self._on_sample = on_sample
        self._on_status = on_status
        self._on_resume = on_resume
        self._thread: Optional[threading.Thread] = None
        self._hwnd: Optional[int] = None
        self._ready = threading.Event()
        self._running = False
        self._device_caps_cache: dict[int, TouchpadDeviceCaps] = {}
        self._last_contact_count = 1
        self._last_scan_time = -1
        self._down_contacts: set[int] = set()
        self._wndproc_ref: Optional[WNDPROC] = None
        self._class_name = f"CornerPadRawInput_{id(self)}"
        self.error_queue: queue.Queue[str] = queue.Queue()

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._ready.clear()
        self._thread = threading.Thread(target=self._run, name="CornerPad-RawInput", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=3.0)

    def stop(self) -> None:
        self._running = False
        if self._hwnd:
            user32.PostMessageW(self._hwnd, WM_STOP_LOOP, 0, 0)
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._thread = None
        self._hwnd = None

    def _run(self) -> None:
        hinst = kernel32.GetModuleHandleW(None)

        def _register_raw_input(target_hwnd: int) -> bool:
            rid = RAWINPUTDEVICE()
            rid.usUsagePage = USAGE_PAGE_DIGITIZER
            rid.usUsage = USAGE_TOUCHPAD
            rid.dwFlags = RIDEV_INPUTSINK
            rid.hwndTarget = target_hwnd
            return bool(user32.RegisterRawInputDevices(ctypes.byref(rid), 1, ctypes.sizeof(RAWINPUTDEVICE)))

        def wnd_proc(hwnd: int, msg: int, wparam: int, lparam: int) -> int:
            if msg == WM_INPUT:
                self._handle_wm_input(lparam)
                return 0
            if msg == WM_POWERBROADCAST and wparam in (PBT_APMRESUMEAUTOMATIC, PBT_APMRESUMESUSPEND):
                self._device_caps_cache.clear()
                _register_raw_input(hwnd)
                if self._on_status:
                    self._on_status("Recovered Precision Touchpad after sleep/wake")
                if self._on_resume:
                    self._on_resume()
                return 1
            if msg == WM_STOP_LOOP:
                user32.DestroyWindow(hwnd)
                return 0
            if msg == WM_DESTROY:
                user32.PostQuitMessage(0)
                return 0
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        self._wndproc_ref = WNDPROC(wnd_proc)
        wc = WNDCLASSW()
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = hinst
        wc.lpszClassName = self._class_name
        user32.RegisterClassW(ctypes.byref(wc))

        # Hidden top-level window (message-only HWND_MESSAGE skips some RIDEV_INPUTSINK updates on Win11)
        hwnd = user32.CreateWindowExW(0, self._class_name, "CornerPadHidden", 0, 0, 0, 0, 0, None, None, hinst, None)
        self._hwnd = hwnd

        ok = _register_raw_input(hwnd)
        if not ok:
            err = f"RegisterRawInputDevices failed (error={kernel32.GetLastError()})"
            self.error_queue.put(err)
            if self._on_status:
                self._on_status(err)
        elif self._on_status:
            self._on_status("Listening to Precision Touchpad")

        self._ready.set()

        msg = wintypes.MSG()
        while self._running and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def _get_caps(self, h_device: int) -> Optional[TouchpadDeviceCaps]:
        cached = self._device_caps_cache.get(h_device)
        if cached is not None:
            return cached
        info = RID_DEVICE_INFO()
        info.cbSize = ctypes.sizeof(RID_DEVICE_INFO)
        sz = wintypes.UINT(info.cbSize)
        if user32.GetRawInputDeviceInfoW(h_device, RIDI_DEVICEINFO, ctypes.byref(info), ctypes.byref(sz)) <= 0:
            return None
        caps = _load_device_caps(h_device, info.u.hid.dwVendorId, info.u.hid.dwProductId)
        if caps:
            self._device_caps_cache[h_device] = caps
        return caps

    def _handle_wm_input(self, lparam: int) -> None:
        hdr_size = ctypes.sizeof(RAWINPUTHEADER)
        size = wintypes.UINT(0)
        if user32.GetRawInputData(lparam, RID_INPUT, None, ctypes.byref(size), hdr_size) != 0:
            return
        if size.value < hdr_size + 8:
            return

        buf = (ctypes.c_byte * size.value)()
        copied = user32.GetRawInputData(lparam, RID_INPUT, buf, ctypes.byref(size), hdr_size)
        if copied != size.value:
            return

        header = RAWINPUTHEADER.from_buffer(buf, 0)
        if header.dwType != RIM_TYPEHID:
            return

        caps = self._get_caps(header.hDevice)
        if not caps:
            return

        # RAWHID starts immediately after RAWINPUTHEADER: dwSizeHid (4B), dwCount (4B), bRawData[]
        rawhid_offset = hdr_size
        dw_size_hid = wintypes.DWORD.from_buffer(buf, rawhid_offset).value
        dw_count = wintypes.DWORD.from_buffer(buf, rawhid_offset + 4).value
        raw_start = rawhid_offset + 8

        now = time.monotonic()
        for report_idx in range(dw_count):
            offset = raw_start + report_idx * dw_size_hid
            if offset + dw_size_hid > size.value:
                break
            report_ptr = ctypes.byref(buf, offset)

            cc_val = wintypes.ULONG(0)
            st_val = wintypes.ULONG(0)
            has_st = (
                hid.HidP_GetUsageValue(
                    HIDP_INPUT, USAGE_PAGE_DIGITIZER, 0, USAGE_SCAN_TIME,
                    ctypes.byref(st_val), caps.preparsed_data, report_ptr, dw_size_hid,
                ) == HIDP_STATUS_SUCCESS
            )
            has_cc = (
                hid.HidP_GetUsageValue(
                    HIDP_INPUT, USAGE_PAGE_DIGITIZER, 0, USAGE_CONTACT_COUNT,
                    ctypes.byref(cc_val), caps.preparsed_data, report_ptr, dw_size_hid,
                ) == HIDP_STATUS_SUCCESS
            )
            if has_cc and cc_val.value > 0:
                self._last_contact_count = int(cc_val.value)
            elif has_st and st_val.value != self._last_scan_time and not has_cc:
                self._last_contact_count = max(1, len(self._down_contacts))
            if has_st:
                self._last_scan_time = int(st_val.value)

            for link in caps.finger_links:
                x_val = wintypes.ULONG(0)
                y_val = wintypes.ULONG(0)
                cid_val = wintypes.ULONG(0)

                x_ok = hid.HidP_GetUsageValue(
                    HIDP_INPUT, USAGE_PAGE_GENERIC, link, USAGE_X,
                    ctypes.byref(x_val), caps.preparsed_data, report_ptr, dw_size_hid,
                ) == HIDP_STATUS_SUCCESS
                y_ok = hid.HidP_GetUsageValue(
                    HIDP_INPUT, USAGE_PAGE_GENERIC, link, USAGE_Y,
                    ctypes.byref(y_val), caps.preparsed_data, report_ptr, dw_size_hid,
                ) == HIDP_STATUS_SUCCESS
                if not (x_ok and y_ok):
                    continue

                hid.HidP_GetUsageValue(
                    HIDP_INPUT, USAGE_PAGE_DIGITIZER, link, USAGE_CONTACT_ID,
                    ctypes.byref(cid_val), caps.preparsed_data, report_ptr, dw_size_hid,
                )
                cid = int(cid_val.value)

                usages = (wintypes.USHORT * 8)()
                usage_count = wintypes.ULONG(8)
                tip_down = False
                confidence = not caps.has_confidence
                if hid.HidP_GetUsages(
                    HIDP_INPUT, USAGE_PAGE_DIGITIZER, link, usages, ctypes.byref(usage_count),
                    caps.preparsed_data, report_ptr, dw_size_hid,
                ) == HIDP_STATUS_SUCCESS:
                    for u_idx in range(usage_count.value):
                        if usages[u_idx] == USAGE_TIP_SWITCH:
                            tip_down = True
                        elif usages[u_idx] == USAGE_CONFIDENCE:
                            confidence = True

                if tip_down:
                    self._down_contacts.add(cid)
                else:
                    self._down_contacts.discard(cid)
                    if not self._down_contacts:
                        self._last_contact_count = 1

                effective_cc = max(self._last_contact_count, len(self._down_contacts))
                norm_x = max(0.0, min(1.0, (x_val.value - caps.x_min) / (caps.x_max - caps.x_min)))
                norm_y = max(0.0, min(1.0, (y_val.value - caps.y_min) / (caps.y_max - caps.y_min)))

                self._on_sample(
                    TouchSample(
                        contact_id=cid,
                        x=norm_x,
                        y=norm_y,
                        tip_down=tip_down,
                        contact_count=effective_cc,
                        timestamp=now,
                        confidence=confidence,
                    )
                )
