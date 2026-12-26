import tkinter as tk
from typing import Callable

BG = "#121816"
CARD = "#161C1A"
INK = "#F4E8D6"
MUTED = "#B1A99C"
TERRA = "#C47A4A"
SAGE = "#6EC48C"
CYAN = "#6FC3D8"
ESPRESSO = "#1A1612"
HAIRLINE = "#383B35"


def compute_calibrated_pct(samples: list[float], edge: str) -> float:
    if not samples:
        return 16.0 if edge in ("left", "right") else 24.0
    if edge == "left":
        val = max(samples) * 100.0 + 3.0
        return round(max(10.0, min(32.0, val)), 1)
    if edge == "right":
        val = (1.0 - min(samples)) * 100.0 + 3.0
        return round(max(10.0, min(32.0, val)), 1)
    val = (1.0 - min(samples)) * 100.0 + 3.0
    return round(max(14.0, min(40.0, val)), 1)


class CalibrationWizard:
    """Warm editorial 3-step Edge Calibration Wizard matching unprompted.cool."""

    STEPS = [
        ("left", "STEP 1 OF 3", "Left Edge", "Slide one finger comfortably up and down the left edge of your trackpad.", TERRA),
        ("right", "STEP 2 OF 3", "Right Edge", "Slide one finger comfortably up and down the right edge of your trackpad.", SAGE),
        ("bottom", "STEP 3 OF 3", "Bottom Edge", "Slide one finger left and right along the bottom edge of your trackpad.", CYAN),
    ]

    def __init__(
        self,
        parent: tk.Tk,
        on_complete: Callable[[float, float, float], None],
        on_close: Callable[[], None],
    ) -> None:
        self._on_complete = on_complete
        self._on_close = on_close
        self._step_idx = 0
        self._samples: dict[str, list[float]] = {"left": [], "right": [], "bottom": []}

        self._win = tk.Toplevel(parent)
        self._win.title("Calibrate Edges — CornerPad")
        self._win.geometry("440x285")
        self._win.resizable(False, False)
        self._win.configure(bg=BG)
        self._win.grab_set()
        self._win.protocol("WM_DELETE_WINDOW", self._cancel)
        try:
            import ctypes
            self._win.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(self._win.winfo_id()) or self._win.winfo_id()
            dark = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), ctypes.sizeof(dark))
            rnd = ctypes.c_int(2)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(rnd), ctypes.sizeof(rnd))
        except Exception:
            pass

        self._card = tk.Frame(
            self._win, bg=CARD, padx=26, pady=22, highlightthickness=1, highlightbackground=HAIRLINE
        )
        self._card.pack(fill="both", expand=True, padx=16, pady=16)

        self._eyebrow = tk.Label(self._card, text="", fg=TERRA, bg=CARD, font=("Segoe UI", 8, "bold"))
        self._eyebrow.pack(anchor="w")
        self._title = tk.Label(self._card, text="", fg=INK, bg=CARD, font=("Georgia", 20))
        self._title.pack(anchor="w", pady=(2, 8))
        self._desc = tk.Label(self._card, text="", fg=MUTED, bg=CARD, font=("Segoe UI", 9), wraplength=350, justify="left")
        self._desc.pack(anchor="w", pady=(0, 14))
        self._stats = tk.Label(self._card, text="Waiting for touch...", fg=CYAN, bg=CARD, font=("Segoe UI", 9, "bold"))
        self._stats.pack(anchor="w")

        btns = tk.Frame(self._card, bg=CARD)
        btns.pack(fill="x", side="bottom", pady=(12, 0))
        tk.Button(
            btns,
            text="Cancel",
            bg=CARD,
            fg=MUTED,
            activebackground="#232A27",
            activeforeground=INK,
            relief="flat",
            highlightthickness=1,
            highlightbackground=HAIRLINE,
            font=("Segoe UI", 9),
            padx=14,
            pady=6,
            cursor="hand2",
            command=self._cancel,
        ).pack(side="left")
        self._next_btn = tk.Button(
            btns,
            text="Next step",
            bg=TERRA,
            fg=ESPRESSO,
            activebackground="#E0925C",
            activeforeground=ESPRESSO,
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            padx=18,
            pady=7,
            cursor="hand2",
            command=self._advance,
        )
        self._next_btn.pack(side="right")

        self._render_step()

    def _render_step(self) -> None:
        edge, eye, title, desc, color = self.STEPS[self._step_idx]
        self._eyebrow.config(text=eye, fg=color)
        self._title.config(text=title)
        self._desc.config(text=desc)
        self._stats.config(text=f"Samples captured: {len(self._samples[edge])}", fg=color)
        self._next_btn.config(text="Finish & apply" if self._step_idx == 2 else "Next step")

    def feed_touch(self, x: float, y: float, tip_down: bool) -> None:
        if not tip_down:
            return
        edge = self.STEPS[self._step_idx][0]
        if edge == "left" and x < 0.45:
            self._samples["left"].append(x)
        elif edge == "right" and x > 0.55:
            self._samples["right"].append(x)
        elif edge == "bottom" and y > 0.50:
            self._samples["bottom"].append(y)
        count = len(self._samples[edge])
        pct = compute_calibrated_pct(self._samples[edge], edge)
        self._stats.config(text=f"Samples: {count}  ·  Suggested edge: {pct:.0f}%")

    def _advance(self) -> None:
        if self._step_idx < 2:
            self._step_idx += 1
            self._render_step()
            return
        left_pct = compute_calibrated_pct(self._samples["left"], "left")
        right_pct = compute_calibrated_pct(self._samples["right"], "right")
        bottom_pct = compute_calibrated_pct(self._samples["bottom"], "bottom")
        self._win.destroy()
        self._on_close()
        self._on_complete(left_pct, right_pct, bottom_pct)

    def _cancel(self) -> None:
        self._win.destroy()
        self._on_close()
