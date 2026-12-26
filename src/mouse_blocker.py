import ctypes
import threading
import time
from ctypes import wintypes
from typing import Optional

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

WH_MOUSE_LL = 14
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_RBUTTONDOWN = 0x0204
WM_RBUTTONUP = 0x0205
WM_MBUTTONDOWN = 0x0207
WM_MBUTTONUP = 0x0208

LLMHF_INJECTED = 0x00000001
LRESULT = ctypes.c_ssize_t

HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
user32.SetWindowsHookExW.restype = wintypes.HHOOK
user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.CallNextHookEx.restype = LRESULT
user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
user32.UnhookWindowsHookEx.restype = wintypes.BOOL
user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostThreadMessageW.restype = wintypes.BOOL
user32.GetMessageW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = wintypes.BOOL


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", POINT),
        ("mouseData", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class EdgeMouseBlocker:
    """
    Suppresses cursor movement and clicks while a finger is active in a CornerPad edge strip.

    Safety guarantees:
    - Runs on a dedicated low-latency Win32 hook thread (never stalls behind Tkinter UI).
    - Auto-expires after `lease_seconds` without a fresh edge touch sample so the mouse can
      NEVER get stuck even if a lift event is missed.
    - Ignores injected events (LLMHF_INJECTED) and releases cleanly on stop().
    - Never blocks WM_LBUTTONUP/WM_RBUTTONUP unless CornerPad itself swallowed the matching down.
    """

    def __init__(self, lease_seconds: float = 0.45) -> None:
        self._lease_seconds = lease_seconds
        self._suppress_until: float = 0.0
        self._swallowed_lbtn = False
        self._swallowed_rbtn = False
        self._enabled = True
        self._thread: Optional[threading.Thread] = None
        self._thread_id: int = 0
        self._hook: Optional[int] = None
        self._hook_ref: Optional[HOOKPROC] = None
        self._ready = threading.Event()
        self._running = False

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        if not enabled:
            self._suppress_until = 0.0

    def set_active(self, active: bool) -> None:
        if active and self._enabled:
            self._suppress_until = time.monotonic() + self._lease_seconds
        else:
            self._suppress_until = 0.0

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._ready.clear()
        self._thread = threading.Thread(target=self._run, name="CornerPad-MouseBlock", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=2.0)

    def stop(self) -> None:
        self._running = False
        self._suppress_until = 0.0
        if self._thread_id:
            user32.PostThreadMessageW(self._thread_id, 0x0012, 0, 0)  # WM_QUIT
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._thread = None
        self._thread_id = 0

    def _run(self) -> None:
        self._thread_id = kernel32.GetCurrentThreadId()

        def hook_proc(n_code: int, w_param: int, l_param: int) -> int:
            if n_code >= 0 and self._enabled and time.monotonic() < self._suppress_until:
                info = MSLLHOOKSTRUCT.from_address(l_param)
                if not (info.flags & LLMHF_INJECTED):
                    if w_param == WM_MOUSEMOVE:
                        return 1
                    if w_param == WM_LBUTTONDOWN:
                        self._swallowed_lbtn = True
                        return 1
                    if w_param == WM_RBUTTONDOWN:
                        self._swallowed_rbtn = True
                        return 1
                    if w_param == WM_MBUTTONDOWN or w_param == WM_MBUTTONUP:
                        return 1
                    if w_param == WM_LBUTTONUP and self._swallowed_lbtn:
                        self._swallowed_lbtn = False
                        return 1
                    if w_param == WM_RBUTTONUP and self._swallowed_rbtn:
                        self._swallowed_rbtn = False
                        return 1
            else:
                # Always pass button-ups through safely when not suppressing
                if w_param == WM_LBUTTONUP:
                    self._swallowed_lbtn = False
                elif w_param == WM_RBUTTONUP:
                    self._swallowed_rbtn = False
            return user32.CallNextHookEx(self._hook, n_code, w_param, l_param)

        self._hook_ref = HOOKPROC(hook_proc)
        # Note: hMod=None is required/safest for WH_MOUSE_LL in Python ctypes on Windows 10/11
        self._hook = user32.SetWindowsHookExW(WH_MOUSE_LL, self._hook_ref, None, 0)
        self._ready.set()

        if not self._hook:
            self._running = False
            return

        msg = wintypes.MSG()
        while self._running and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

        if self._hook:
            user32.UnhookWindowsHookEx(self._hook)
            self._hook = None
