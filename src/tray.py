import ctypes
import threading
from ctypes import wintypes
from typing import Callable, Optional

shell32 = ctypes.windll.shell32
user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

WM_APP = 0x8000
WM_TRAYICON = WM_APP + 100
WM_DESTROY = 0x0002
WM_RBUTTONUP = 0x0205
WM_LBUTTONDBLCLK = 0x0203

NIM_ADD = 0x00000000
NIM_DELETE = 0x00000002
NIF_MESSAGE = 0x00000001
NIF_ICON = 0x00000002
NIF_TIP = 0x00000004

IDI_APPLICATION = 32512
IMAGE_ICON = 1
LR_LOADFROMFILE = 0x0010
MF_STRING = 0x00000000
TPM_RETURNCMD = 0x0100
TPM_NONOTIFY = 0x0080

CMD_OPEN = 1001
CMD_TOGGLE = 1002
CMD_EXIT = 1003

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.CreateWindowExW.restype = wintypes.HWND
user32.LoadIconW.restype = wintypes.HICON
user32.LoadImageW.restype = wintypes.HANDLE
user32.CreatePopupMenu.restype = wintypes.HMENU


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT), ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR),
    ]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
    ]


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class NativeTrayIcon:
    """Zero-dependency Windows system tray icon via Shell_NotifyIconW."""

    def __init__(
        self,
        on_open: Callable[[], None],
        on_toggle: Callable[[], bool],
        on_exit: Callable[[], None],
        icon_path: Optional[str] = None,
    ) -> None:
        self._on_open = on_open
        self._on_toggle = on_toggle
        self._on_exit = on_exit
        self._icon_path = icon_path
        self._hwnd: Optional[int] = None
        self._nid: Optional[NOTIFYICONDATAW] = None
        self._thread: Optional[threading.Thread] = None
        self._wndproc_ref: Optional[WNDPROC] = None
        self._class_name = f"CornerPadTray_{id(self)}"

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="CornerPad-Tray", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._nid:
            shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self._nid))
            self._nid = None
        if self._hwnd:
            user32.PostMessageW(self._hwnd, WM_DESTROY, 0, 0)
            self._hwnd = None

    def _run(self) -> None:
        hinst = kernel32.GetModuleHandleW(None)

        def wnd_proc(hwnd: int, msg: int, wparam: int, lparam: int) -> int:
            if msg == WM_TRAYICON:
                event = lparam & 0xFFFF
                if event == WM_LBUTTONDBLCLK:
                    self._on_open()
                    return 0
                if event == WM_RBUTTONUP:
                    self._show_menu(hwnd)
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

        hwnd = user32.CreateWindowExW(0, self._class_name, "CornerPadTray", 0, 0, 0, 0, 0, None, None, hinst, None)
        self._hwnd = hwnd

        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAYICON
        hicon = None
        if self._icon_path:
            sm_cx = user32.GetSystemMetrics(49) or 16  # SM_CXSMICON
            sm_cy = user32.GetSystemMetrics(50) or 16  # SM_CYSMICON
            hicon = user32.LoadImageW(None, self._icon_path, IMAGE_ICON, sm_cx, sm_cy, LR_LOADFROMFILE)
        nid.hIcon = hicon or user32.LoadIconW(None, ctypes.cast(IDI_APPLICATION, wintypes.LPCWSTR))
        nid.szTip = "CornerPad — Trackpad Corner Controls"
        self._nid = nid
        shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid))

        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def _show_menu(self, hwnd: int) -> None:
        menu = user32.CreatePopupMenu()
        user32.AppendMenuW(menu, MF_STRING, CMD_OPEN, "Open CornerPad")
        user32.AppendMenuW(menu, MF_STRING, CMD_TOGGLE, "Pause / Resume")
        user32.AppendMenuW(menu, MF_STRING, CMD_EXIT, "Exit")

        pt = POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        user32.SetForegroundWindow(hwnd)
        cmd = user32.TrackPopupMenu(menu, TPM_RETURNCMD | TPM_NONOTIFY, pt.x, pt.y, 0, hwnd, None)
        user32.DestroyMenu(menu)

        if cmd == CMD_OPEN:
            self._on_open()
        elif cmd == CMD_TOGGLE:
            self._on_toggle()
        elif cmd == CMD_EXIT:
            self._on_exit()
