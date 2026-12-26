import ctypes
from ctypes import wintypes
import threading
import uuid
from typing import Optional

ole32 = ctypes.windll.ole32
CLSCTX_ALL = 23
E_RENDER = 0
E_MULTIMEDIA = 1
COINIT_APARTMENTTHREADED = 0x2


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def from_str(cls, text: str) -> "GUID":
        u = uuid.UUID(text)
        data4 = (ctypes.c_ubyte * 8)(*u.bytes[8:])
        return cls(u.time_low, u.time_mid, u.time_hi_version, data4)


CLSID_MMDeviceEnumerator = GUID.from_str("{BCDE0395-E52F-467C-8E3D-C4579291692E}")
IID_IMMDeviceEnumerator = GUID.from_str("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
IID_IAudioEndpointVolume = GUID.from_str("{5CDF2C82-841E-4546-9722-0CF74078229A}")


def _get_vtable_fn(obj_ptr: ctypes.c_void_p, index: int, restype, *argtypes):
    vtable = ctypes.cast(obj_ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    func_type = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
    return func_type(vtable[index])


class CoreAudioVolumeController:
    """
    Changes Windows master volume directly via IAudioEndpointVolume COM API.
    Completely silent — never triggers the default Windows 11 volume flyout!
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tls = threading.local()

    def _with_endpoint(self, fn):
        if not getattr(self._tls, "co_init", False):
            ole32.CoInitializeEx(None, COINIT_APARTMENTTHREADED)
            self._tls.co_init = True
        enum_ptr = ctypes.c_void_p()
        dev_ptr = ctypes.c_void_p()
        vol_ptr = ctypes.c_void_p()
        try:
            hr = ole32.CoCreateInstance(
                ctypes.byref(CLSID_MMDeviceEnumerator),
                None,
                CLSCTX_ALL,
                ctypes.byref(IID_IMMDeviceEnumerator),
                ctypes.byref(enum_ptr),
            )
            if hr != 0 or not enum_ptr.value:
                return None

            get_default = _get_vtable_fn(
                enum_ptr, 4, ctypes.c_long, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)
            )
            if get_default(enum_ptr, E_RENDER, E_MULTIMEDIA, ctypes.byref(dev_ptr)) != 0 or not dev_ptr.value:
                return None

            activate = _get_vtable_fn(
                dev_ptr, 3, ctypes.c_long, ctypes.POINTER(GUID), wintypes.DWORD, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)
            )
            if activate(dev_ptr, ctypes.byref(IID_IAudioEndpointVolume), CLSCTX_ALL, None, ctypes.byref(vol_ptr)) != 0 or not vol_ptr.value:
                return None

            return fn(vol_ptr)
        finally:
            for ptr in (vol_ptr, dev_ptr, enum_ptr):
                if ptr.value:
                    try:
                        release = _get_vtable_fn(ptr, 2, wintypes.ULONG)
                        release(ptr)
                    except Exception:
                        pass

    def get_volume_percent(self) -> Optional[int]:
        with self._lock:
            def _read(vol_ptr: ctypes.c_void_p) -> Optional[int]:
                get_scalar = _get_vtable_fn(vol_ptr, 9, ctypes.c_long, ctypes.POINTER(ctypes.c_float))
                level = ctypes.c_float(0.0)
                if get_scalar(vol_ptr, ctypes.byref(level)) == 0:
                    return int(round(max(0.0, min(1.0, level.value)) * 100))
                return None

            return self._with_endpoint(_read)

    def adjust_percent(self, delta_percent: int) -> Optional[int]:
        with self._lock:
            def _adjust(vol_ptr: ctypes.c_void_p) -> Optional[int]:
                get_scalar = _get_vtable_fn(vol_ptr, 9, ctypes.c_long, ctypes.POINTER(ctypes.c_float))
                set_scalar = _get_vtable_fn(vol_ptr, 7, ctypes.c_long, ctypes.c_float, ctypes.c_void_p)
                level = ctypes.c_float(0.0)
                if get_scalar(vol_ptr, ctypes.byref(level)) != 0:
                    return None
                new_level = max(0.0, min(1.0, level.value + (delta_percent / 100.0)))
                if set_scalar(vol_ptr, ctypes.c_float(new_level), None) == 0:
                    # Auto-unmute when turning volume up
                    if delta_percent > 0:
                        set_mute = _get_vtable_fn(vol_ptr, 14, ctypes.c_long, wintypes.BOOL, ctypes.c_void_p)
                        set_mute(vol_ptr, False, None)
                    return int(round(new_level * 100))
                return None

            return self._with_endpoint(_adjust)

    def toggle_mute(self) -> Optional[bool]:
        with self._lock:
            def _toggle(vol_ptr: ctypes.c_void_p) -> Optional[bool]:
                get_mute = _get_vtable_fn(vol_ptr, 15, ctypes.c_long, ctypes.POINTER(wintypes.BOOL))
                set_mute = _get_vtable_fn(vol_ptr, 14, ctypes.c_long, wintypes.BOOL, ctypes.c_void_p)
                muted = wintypes.BOOL(False)
                if get_mute(vol_ptr, ctypes.byref(muted)) != 0:
                    return None
                target = not bool(muted.value)
                if set_mute(vol_ptr, target, None) == 0:
                    return target
                return None

            return self._with_endpoint(_toggle)
