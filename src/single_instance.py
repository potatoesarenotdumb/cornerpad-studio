import ctypes
from ctypes import wintypes

kernel32 = ctypes.windll.kernel32
user32 = ctypes.windll.user32

ERROR_ALREADY_EXISTS = 183
MUTEX_NAME = "Local\\CornerPadStudio_SingleInstance"
RESTORE_TITLE = "CornerPad Studio — ASUS TUF A15 Trackpad Customizer"
SW_RESTORE = 9

kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CreateMutexW.restype = wintypes.HANDLE
kernel32.GetLastError.restype = wintypes.DWORD
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowW.restype = wintypes.HWND
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]


class SingleInstanceGuard:
    """Prevents multiple CornerPad instances from fighting over WH_MOUSE_LL."""

    def __init__(self, name: str = MUTEX_NAME) -> None:
        self._name = name
        self._handle: int = 0
        self.is_primary = False

    def acquire(self) -> bool:
        self._handle = kernel32.CreateMutexW(None, False, self._name)
        if not self._handle:
            self.is_primary = False
            return False
        if kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
            self.is_primary = False
            kernel32.CloseHandle(self._handle)
            self._handle = 0
            return False
        self.is_primary = True
        return True

    def focus_existing_window(self) -> bool:
        hwnd = user32.FindWindowW(None, RESTORE_TITLE)
        if hwnd:
            user32.ShowWindow(hwnd, SW_RESTORE)
            user32.SetForegroundWindow(hwnd)
            return True
        return False

    def release(self) -> None:
        if self._handle:
            kernel32.CloseHandle(self._handle)
            self._handle = 0
            self.is_primary = False
