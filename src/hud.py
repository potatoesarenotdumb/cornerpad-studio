import ctypes
import tkinter as tk
from typing import Optional

from .config import CornerPadConfig

user32 = ctypes.windll.user32
dwmapi = ctypes.windll.dwmapi
GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TOPMOST = 0x00000008

BG_PANEL = "#161C1A"
INK = "#F4E8D6"
HAIRLINE = "#2E3531"
ACCENT_TERRA = "#C47A4A"
ACCENT_CYAN = "#6FC3D8"
ACCENT_SAGE = "#6EC48C"


class FloatingHud:
    """Warm dark editorial HUD matching unprompted.cool (zero animation, never steals focus)."""

    def __init__(self, root: tk.Tk, config: CornerPadConfig) -> None:
        self._root = root
        self._config = config
        self._win = tk.Toplevel(root)
        self._win.overrideredirect(True)
        self._win.attributes("-topmost", True)
        self._win.attributes("-alpha", config.hud_alpha)
        self._win.configure(bg=BG_PANEL)
        self._win.withdraw()

        self._frame = tk.Frame(
            self._win,
            bg=BG_PANEL,
            padx=20,
            pady=12,
            highlightthickness=1,
            highlightbackground=HAIRLINE,
        )
        self._frame.pack(fill="both", expand=True)

        self._eyebrow = tk.Label(
            self._frame,
            text="",
            fg=ACCENT_TERRA,
            bg=BG_PANEL,
            font=("Segoe UI", 7, "bold"),
        )
        self._eyebrow.pack()

        self._label = tk.Label(
            self._frame,
            text="",
            fg=INK,
            bg=BG_PANEL,
            font=("Georgia", 13),
        )
        self._label.pack(pady=(2, 0))

        self._bar_canvas = tk.Canvas(
            self._frame, width=168, height=3, bg="#252C29", highlightthickness=0
        )
        self._bar_canvas.pack(pady=(8, 0))
        self._bar_rect = self._bar_canvas.create_rectangle(0, 0, 0, 3, fill=ACCENT_TERRA, width=0)

        self._hide_after_id: Optional[str] = None
        self._win.update_idletasks()
        self._apply_style()

    def _apply_style(self) -> None:
        try:
            hwnd = user32.GetParent(self._win.winfo_id()) or self._win.winfo_id()
            style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(
                hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST
            )
            rnd = ctypes.c_int(2)
            dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(rnd), ctypes.sizeof(rnd))
        except Exception:
            pass

    def show(self, kind: str, text: str, percent: Optional[int] = None) -> None:
        color = {
            "BRIGHTNESS": ACCENT_TERRA,
            "VOLUME": ACCENT_SAGE,
            "SEEK": ACCENT_CYAN,
            "SCROLL": "#B8A9D9",
            "TABS": ACCENT_SAGE,
            "MEDIA": ACCENT_TERRA,
        }.get(kind, self._config.accent_hex())

        self._win.attributes("-alpha", max(0.35, min(1.0, self._config.hud_alpha)))
        self._frame.config(highlightbackground=color)
        self._eyebrow.config(text=kind.upper(), fg=color)
        self._label.config(text=text)
        if percent is None:
            self._bar_canvas.pack_forget()
        else:
            self._bar_canvas.pack(pady=(8, 0))
            width = int(168 * max(0, min(100, percent)) / 100.0)
            self._bar_canvas.coords(self._bar_rect, 0, 0, width, 3)
            self._bar_canvas.itemconfig(self._bar_rect, fill=color)

        self._win.update_idletasks()
        sw = self._root.winfo_screenwidth()
        sh = self._root.winfo_screenheight()
        ww = self._win.winfo_reqwidth()
        wh = self._win.winfo_reqheight()

        pos = self._config.hud_position
        if pos == "bottom_center":
            x, y = (sw - ww) // 2, sh - wh - 84
        elif pos == "top_right":
            x, y = sw - ww - 28, 36
        elif pos == "top_left":
            x, y = 28, 36
        else:
            x, y = (sw - ww) // 2, 52

        self._win.geometry(f"{ww}x{wh}+{x}+{y}")
        self._win.deiconify()
        self._win.lift()

        if self._hide_after_id:
            self._root.after_cancel(self._hide_after_id)
        self._hide_after_id = self._root.after(
            max(400, min(4000, self._config.hud_duration_ms)), self._win.withdraw
        )

    def cancel(self) -> None:
        if self._hide_after_id:
            try:
                self._root.after_cancel(self._hide_after_id)
            except Exception:
                pass
            self._hide_after_id = None
