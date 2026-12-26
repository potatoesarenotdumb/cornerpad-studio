import ctypes
import math
import queue
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Optional

from .actions import (
    SystemActions,
    get_foreground_exe,
    is_autostart_enabled,
    set_autostart,
)
from .calibration import CalibrationWizard
from .config import (
    ACCENT_THEMES,
    ALL_ACTIONS,
    HUD_POSITIONS,
    RECOMMENDED_APP_PROFILES,
    CornerPadConfig,
)
from .dial_sound import DIAL_SOUND_STYLES
from .gestures import (
    ZONE_BOTTOM,
    ZONE_LEFT,
    ZONE_RIGHT,
    ZONE_TOP,
    CornerGestureEngine,
)
from .hud import FloatingHud
from .icon_gen import ensure_icon_file
from .mouse_blocker import EdgeMouseBlocker
from .single_instance import RESTORE_TITLE
from .touchpad import PrecisionTouchpadListener, TouchSample, discover_touchpad_info
from .tray import NativeTrayIcon

# unprompted.cool palette refined with Raycast / Linear hairline contrast
BG = "#121816"
PANEL = "#161C1A"
SURFACE = "#131917"
ROW_DIV = "#202724"
HAIRLINE = "#2C3430"
HAIRLINE_STRONG = "#3C443F"
INK = "#F4E8D6"
INK_SOFT = "#DCD2C2"
MUTED = "#9E978B"
DIM = "#5E6560"
ESPRESSO = "#181410"
TERRA = "#C47A4A"
TERRA_BRIGHT = "#DC8F5B"
CYAN = "#6FC3D8"
SAGE = "#6EC48C"
PLUM = "#B8A9D9"

ACTION_LABEL_BY_ID = dict(ALL_ACTIONS)
ACTION_ID_BY_LABEL = {label: aid for aid, label in ALL_ACTIONS}

TAB_ITEMS = [
    ("map", "Edge Map"),
    ("sens", "Feel"),
    ("prof", "Profiles"),
    ("hud", "Behavior"),
    ("excl", "Exclusions"),
]


def draw_rounded_rect(
    canvas: tk.Canvas,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    r: float,
    *,
    fill: str = "",
    outline: str = "",
    width: float = 1,
) -> None:
    """Crisp geometric rounded rectangle (arcs + rects) without smooth-polygon wobble."""
    r = max(0.0, min(r, (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    d = r * 2.0
    if fill:
        canvas.create_rectangle(x1 + r, y1, x2 - r, y2, fill=fill, width=0)
        canvas.create_rectangle(x1, y1 + r, x2, y2 - r, fill=fill, width=0)
        if r > 0:
            canvas.create_oval(x1, y1, x1 + d, y1 + d, fill=fill, width=0)
            canvas.create_oval(x2 - d, y1, x2, y1 + d, fill=fill, width=0)
            canvas.create_oval(x1, y2 - d, x1 + d, y2, fill=fill, width=0)
            canvas.create_oval(x2 - d, y2 - d, x2, y2, fill=fill, width=0)
    if outline and width > 0:
        if r > 0:
            canvas.create_arc(x1, y1, x1 + d, y1 + d, start=90, extent=90, style="arc", outline=outline, width=width)
            canvas.create_arc(x2 - d, y1, x2, y1 + d, start=0, extent=90, style="arc", outline=outline, width=width)
            canvas.create_arc(x1, y2 - d, x1 + d, y2, start=180, extent=90, style="arc", outline=outline, width=width)
            canvas.create_arc(x2 - d, y2 - d, x2, y2, start=270, extent=90, style="arc", outline=outline, width=width)
        canvas.create_line(x1 + r, y1, x2 - r, y1, fill=outline, width=width)
        canvas.create_line(x1 + r, y2, x2 - r, y2, fill=outline, width=width)
        canvas.create_line(x1, y1 + r, x1, y2 - r, fill=outline, width=width)
        canvas.create_line(x2, y1 + r, x2, y2 - r, fill=outline, width=width)


def _blend_hex(c1: str, c2: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    r1, g1, b1 = int(c1[1:3], 16), int(c1[3:5], 16), int(c1[5:7], 16)
    r2, g2, b2 = int(c2[1:3], 16), int(c2[3:5], 16), int(c2[5:7], 16)
    return f"#{int(r1 + (r2 - r1) * t):02x}{int(g1 + (g2 - g1) * t):02x}{int(b1 + (b2 - b1) * t):02x}"


class PillButton(tk.Canvas):
    """Refined 999px pill button with crisp arc corners."""

    def __init__(
        self,
        parent: tk.Widget,
        text: str,
        command: Callable[[], None],
        *,
        variant: str = "secondary",  # "primary" | "secondary" | "ghost"
        width: Optional[int] = None,
        height: int = 34,
        bg_canvas: str = BG,
        font: tuple = ("Segoe UI", 9, "bold"),
        accent: str = TERRA,
    ) -> None:
        self._text = text
        self._command = command
        self._variant = variant
        self._height = height
        self._font = font
        self._accent = accent
        self._hover = False
        self._bg_canvas = bg_canvas
        self._width = width or max(68, len(text) * 8 + 26)

        super().__init__(
            parent,
            width=self._width,
            height=self._height,
            bg=bg_canvas,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<ButtonRelease-1>", self._on_release)
        self._draw()

    def _on_release(self, event: tk.Event) -> None:
        if 0 <= event.x <= self._width and 0 <= event.y <= self._height:
            self._command()

    def configure_pill(
        self,
        *,
        text: Optional[str] = None,
        variant: Optional[str] = None,
        accent: Optional[str] = None,
    ) -> None:
        if text is not None:
            self._text = text
        if variant is not None:
            self._variant = variant
        if accent is not None:
            self._accent = accent
        self._draw()

    def _set_hover(self, value: bool) -> None:
        if self._hover != value:
            self._hover = value
            self._draw()

    def _draw(self) -> None:
        self.delete("all")
        w, h = self._width, self._height
        r = (h - 2) / 2.0
        if self._variant == "primary":
            fill = TERRA_BRIGHT if (self._hover and self._accent == TERRA) else (
                _blend_hex(self._accent, "#FFFFFF", 0.12) if self._hover else self._accent
            )
            outline = fill
            fg = ESPRESSO
        elif self._variant == "secondary":
            fill = "#202724" if self._hover else PANEL
            outline = HAIRLINE_STRONG if self._hover else HAIRLINE
            fg = INK
        else:
            fill = "#1C2320" if self._hover else self._bg_canvas
            outline = HAIRLINE if self._hover else ""
            fg = INK if self._hover else MUTED

        draw_rounded_rect(self, 1, 1, w - 1, h - 1, r, fill=fill, outline=outline, width=1)
        self.create_text(w / 2.0, h / 2.0, text=self._text, fill=fg, font=self._font)


class PillSegmentedTabs(tk.Canvas):
    """Minimal pill tab bar matching unprompted.cool with Linear-crisp geometry."""

    def __init__(
        self,
        parent: tk.Widget,
        items: list[tuple[str, str]],
        active_key: str,
        on_select: Callable[[str], None],
        *,
        width: int = 540,
        height: int = 38,
        accent: str = TERRA,
    ) -> None:
        self._items = items
        self._active = active_key
        self._on_select = on_select
        self._width = width
        self._height = height
        self._accent = accent
        self._hover_idx: Optional[int] = None

        super().__init__(
            parent,
            width=width,
            height=height,
            bg=BG,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self.bind("<Motion>", lambda e: self._set_hover(self._idx_at(e.x)))
        self.bind("<Leave>", lambda _e: self._set_hover(None))
        self.bind("<ButtonRelease-1>", self._on_click)
        self._draw()

    def set_accent(self, accent: str) -> None:
        if self._accent != accent:
            self._accent = accent
            self._draw()

    def _idx_at(self, x: float) -> int:
        seg_w = (self._width - 8) / len(self._items)
        return max(0, min(len(self._items) - 1, int((x - 4) // seg_w)))

    def _set_hover(self, idx: Optional[int]) -> None:
        if self._hover_idx != idx:
            self._hover_idx = idx
            self._draw()

    def _on_click(self, event: tk.Event) -> None:
        key = self._items[self._idx_at(event.x)][0]
        if key != self._active:
            self._active = key
            self._draw()
            self._on_select(key)

    def _draw(self) -> None:
        self.delete("all")
        w, h = self._width, self._height
        draw_rounded_rect(self, 1, 1, w - 1, h - 1, (h - 2) / 2.0, fill=PANEL, outline=HAIRLINE, width=1)
        seg_w = (w - 8) / len(self._items)
        for i, (key, label) in enumerate(self._items):
            x1 = 4 + i * seg_w
            x2 = x1 + seg_w
            if key == self._active:
                draw_rounded_rect(self, x1 + 1, 4, x2 - 1, h - 4, (h - 8) / 2.0, fill=self._accent)
                self.create_text((x1 + x2) / 2.0, h / 2.0, text=label, fill=ESPRESSO, font=("Segoe UI", 9, "bold"))
            else:
                if i == self._hover_idx:
                    draw_rounded_rect(self, x1 + 2, 5, x2 - 2, h - 5, (h - 10) / 2.0, fill="#1F2623")
                self.create_text(
                    (x1 + x2) / 2.0,
                    h / 2.0,
                    text=label,
                    fill=INK if i == self._hover_idx else MUTED,
                    font=("Segoe UI", 9),
                )


class MinimalToggle(tk.Canvas):
    """Sleek capsule on/off switch replacing chunky default Tk checkboxes."""

    def __init__(
        self,
        parent: tk.Widget,
        var: tk.BooleanVar,
        command: Callable[[], None],
        *,
        bg_canvas: str = PANEL,
        accent: str = TERRA,
    ) -> None:
        self._var = var
        self._command = command
        self._accent = accent
        self._hover = False
        super().__init__(
            parent, width=36, height=20, bg=bg_canvas, highlightthickness=0, bd=0, cursor="hand2"
        )
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<ButtonRelease-1>", self._on_release)
        self._draw()

    def _on_release(self, event: tk.Event) -> None:
        if 0 <= event.x <= 36 and 0 <= event.y <= 20:
            self._toggle()

    def set_accent(self, accent: str) -> None:
        if self._accent != accent:
            self._accent = accent
            self._draw()

    def sync(self) -> None:
        self._draw()

    def _set_hover(self, val: bool) -> None:
        if self._hover != val:
            self._hover = val
            self._draw()

    def _toggle(self, _e: Optional[tk.Event] = None) -> None:
        self._var.set(not self._var.get())
        self._draw()
        self._command()

    def _draw(self) -> None:
        self.delete("all")
        on = bool(self._var.get())
        track = (
            (_blend_hex(self._accent, "#FFFFFF", 0.10) if self._hover else self._accent)
            if on
            else ("#2D3531" if self._hover else "#242B28")
        )
        outline = track if on else (HAIRLINE_STRONG if self._hover else HAIRLINE)
        draw_rounded_rect(self, 1, 1, 35, 19, 9, fill=track, outline=outline, width=1)
        kx = 25 if on else 11
        knob = ESPRESSO if on else (INK if self._hover else "#C6BEB2")
        self.create_oval(kx - 6, 4, kx + 6, 16, fill=knob, width=0)


class MinimalSlider(tk.Canvas):
    """Raycast/Linear-style thin track slider with accent fill and smooth circular thumb."""

    def __init__(
        self,
        parent: tk.Widget,
        var: tk.Variable,
        lo: float,
        hi: float,
        on_change: Callable[[float], None],
        *,
        bg_canvas: str = PANEL,
        accent: str = TERRA,
        height: int = 24,
        is_int: bool = False,
        on_release: Optional[Callable[[], None]] = None,
    ) -> None:
        self._var = var
        self._lo = float(lo)
        self._hi = float(hi)
        self._on_change = on_change
        self._on_release_cb = on_release
        self._is_int = is_int
        self._accent = accent
        self._hover = False
        self._dragging = False
        self._w = 180
        self._h = height
        super().__init__(
            parent, width=self._w, height=self._h, bg=bg_canvas, highlightthickness=0, bd=0, cursor="hand2"
        )
        self.bind("<Configure>", self._on_configure)
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)

    def set_accent(self, accent: str) -> None:
        if self._accent != accent:
            self._accent = accent
            self._draw()

    def sync(self) -> None:
        self._draw()

    def _on_configure(self, event: tk.Event) -> None:
        if event.width > 20:
            self._w = event.width
            self._draw()

    def _set_hover(self, val: bool) -> None:
        if self._hover != val:
            self._hover = val
            self._draw()

    def _val_from_x(self, x: float) -> float:
        pad = 9.0
        usable = max(1.0, self._w - pad * 2)
        t = max(0.0, min(1.0, (x - pad) / usable))
        return self._lo + t * (self._hi - self._lo)

    def _apply_x(self, x: float) -> None:
        raw = self._val_from_x(x)
        val: float = float(int(round(raw))) if self._is_int else raw
        self._var.set(int(round(raw)) if self._is_int else raw)
        self._draw()
        self._on_change(val)

    def _on_press(self, event: tk.Event) -> None:
        self._dragging = True
        self._apply_x(event.x)

    def _on_drag(self, event: tk.Event) -> None:
        if self._dragging:
            self._apply_x(event.x)

    def _on_release(self, _event: tk.Event) -> None:
        self._dragging = False
        self._draw()
        if self._on_release_cb:
            self._on_release_cb()

    def _draw(self) -> None:
        self.delete("all")
        w, h = self._w, self._h
        pad = 9.0
        cy = h / 2.0
        val = float(self._var.get())
        t = 0.0 if self._hi <= self._lo else max(0.0, min(1.0, (val - self._lo) / (self._hi - self._lo)))
        tx = pad + t * max(1.0, w - pad * 2)

        # Base muted track
        draw_rounded_rect(self, pad, cy - 2, w - pad, cy + 2, 2, fill="#262D2A")
        # Active accent fill
        if tx > pad + 1:
            draw_rounded_rect(self, pad, cy - 2, tx, cy + 2, 2, fill=self._accent)
        # Hover halo
        if self._hover or self._dragging:
            self.create_oval(tx - 10, cy - 10, tx + 10, cy + 10, fill=_blend_hex(PANEL, self._accent, 0.22), width=0)
        # Smooth circular thumb
        r = 6.5 if (self._hover or self._dragging) else 5.5
        self.create_oval(tx - r, cy - r, tx + r, cy + r, fill=INK, outline=self._accent, width=1.5)


class CornerPadApp:
    def __init__(self) -> None:
        self.config = CornerPadConfig.load()
        self._ui_queue: queue.Queue[tuple] = queue.Queue()
        self._closing = False
        self._active_tab = "map"

        self._toggles: list[MinimalToggle] = []
        self._sliders: list[tuple[MinimalSlider, tk.Label, Callable[[float], str]]] = []
        self._eyebrows: list[tk.Label] = []
        self._accent_pills: list[PillButton] = []
        self._last_pad_sig: Optional[tuple] = None
        self._last_dial_sig: Optional[tuple] = None
        self._save_after_id: Optional[str] = None
        self._prof_keys: list[str] = []

        self.root = tk.Tk()
        self.root.title(RESTORE_TITLE)
        self.root.geometry("660x744")
        self.root.minsize(620, 660)
        self.root.configure(bg=BG)
        self.root.protocol("WM_DELETE_WINDOW", self._minimize_to_tray)

        self._icon_path: Optional[str] = None
        try:
            self._icon_path = ensure_icon_file()
            self.root.iconbitmap(self._icon_path)
        except Exception:
            self._icon_path = None
        self._apply_dark_titlebar()

        self._wizard: Optional[CalibrationWizard] = None
        self.hud = FloatingHud(self.root, self.config)
        self.actions = SystemActions(on_hud=self._queue_hud)
        self.actions.sync_external_monitors = self.config.sync_external_monitors
        self.actions.dial_sound.configure(
            self.config.enable_dial_sound,
            self.config.dial_sound_volume,
            self.config.dial_sound_style,
        )
        self.engine = CornerGestureEngine(self.config, self.actions)
        self.mouse_blocker = EdgeMouseBlocker()
        self.mouse_blocker.set_enabled(self.config.block_touchpad_in_edges)
        self.listener = PrecisionTouchpadListener(
            on_sample=self._on_touch_sample,
            on_status=lambda msg: self._ui_queue.put(("status", msg)),
            on_resume=self.actions.brightness.resync,
        )
        self.tray = NativeTrayIcon(
            on_open=lambda: self._ui_queue.put(("show",)),
            on_toggle=self._toggle_from_tray,
            on_exit=lambda: self._ui_queue.put(("exit",)),
            icon_path=self._icon_path,
        )

        self._last_dot_xy: Optional[tuple[float, float, bool]] = None
        self._last_action_text = tk.StringVar(value="Ready to glide")
        self._status_text = tk.StringVar(value="Initializing touchpad...")
        self._status_connected = False
        self._active_app_text = tk.StringVar(value="checking...")

        self._init_vars()
        self._build_styles()
        self._build_ui()
        self._draw_pad(force=True)

        info = discover_touchpad_info()
        if info:
            self._status_connected = True
            self._status_text.set(
                f"ELAN1203 ({info['vid']}:{info['pid']})  ·  {info['x_range'][1]}×{info['y_range'][1]}"
            )
            self._status_dot.config(fg=SAGE)
        else:
            self._status_text.set("No Precision Touchpad detected")
            self._status_dot.config(fg=MUTED)

        self.mouse_blocker.start()
        self.listener.start()
        self.tray.start()

        if self.config.start_minimized:
            self.root.withdraw()

        self._poll_queue()
        self._poll_foreground_app()

    def _init_vars(self) -> None:
        c = self.config
        self._left_en = tk.BooleanVar(value=c.left_enabled)
        self._right_en = tk.BooleanVar(value=c.right_enabled)
        self._bottom_en = tk.BooleanVar(value=c.bottom_enabled)
        self._top_en = tk.BooleanVar(value=c.top_enabled)

        self._left_act = tk.StringVar(value=ACTION_LABEL_BY_ID.get(c.left_action, "Brightness"))
        self._right_act = tk.StringVar(value=ACTION_LABEL_BY_ID.get(c.right_action, "Volume"))
        self._bottom_act = tk.StringVar(value=ACTION_LABEL_BY_ID.get(c.bottom_action, "Video Seek"))
        self._top_act = tk.StringVar(value=ACTION_LABEL_BY_ID.get(c.top_action, "Play / Pause"))

        self._left_inv = tk.BooleanVar(value=c.invert_left)
        self._right_inv = tk.BooleanVar(value=c.invert_right)
        self._bottom_inv = tk.BooleanVar(value=c.invert_bottom)
        self._top_inv = tk.BooleanVar(value=c.invert_top)

        self._left_w = tk.DoubleVar(value=c.left_width_pct)
        self._right_w = tk.DoubleVar(value=c.right_width_pct)
        self._bottom_h = tk.DoubleVar(value=c.bottom_height_pct)
        self._top_h = tk.DoubleVar(value=c.top_height_pct)
        self._slide_sens = tk.DoubleVar(value=c.slide_sensitivity)
        self._seek_sens = tk.DoubleVar(value=c.seek_sensitivity)
        self._accel_en = tk.BooleanVar(value=c.enable_acceleration)
        self._bright_step = tk.IntVar(value=c.brightness_step)
        self._vol_steps = tk.IntVar(value=c.volume_steps_per_tick)
        self._scroll_amt = tk.IntVar(value=c.scroll_amount)

        self._seek_mode = tk.StringVar(value=c.seek_mode)
        self._custom_back = tk.StringVar(value=c.custom_seek_back)
        self._custom_fwd = tk.StringVar(value=c.custom_seek_fwd)

        self._tap_en = tk.BooleanVar(value=c.enable_tap_in_zones)
        self._tap_min = tk.IntVar(value=c.tap_min_ms)
        self._tap_max = tk.IntVar(value=c.tap_max_ms)
        self._multi_en = tk.BooleanVar(value=c.ignore_multifinger)
        self._block_en = tk.BooleanVar(value=c.block_touchpad_in_edges)
        self._fullscreen_pause = tk.BooleanVar(value=c.pause_on_fullscreen)
        self._sync_ext = tk.BooleanVar(value=c.sync_external_monitors)
        self._dial_sound_en = tk.BooleanVar(value=c.enable_dial_sound)
        self._dial_sound_vol = tk.DoubleVar(value=c.dial_sound_volume)
        style_lbl = dict(DIAL_SOUND_STYLES).get(c.dial_sound_style, "Warm Felt (Calm Soft Tick)")
        self._dial_sound_style = tk.StringVar(value=style_lbl)

        self._hud_en = tk.BooleanVar(value=c.show_hud)
        self._hud_bright_en = tk.BooleanVar(value=c.show_brightness_bar)
        self._hud_vol_en = tk.BooleanVar(value=c.show_hud_for_volume)
        self._hud_seek_en = tk.BooleanVar(value=c.show_hud_for_seek)
        self._hud_pos = tk.StringVar(value=c.hud_position)
        self._hud_alpha = tk.DoubleVar(value=c.hud_alpha)
        self._hud_dur = tk.IntVar(value=c.hud_duration_ms)

        self._start_min = tk.BooleanVar(value=c.start_minimized)
        self._autostart = tk.BooleanVar(value=is_autostart_enabled())
        self._accent = tk.StringVar(value=c.accent_color)
        self._excl_entry = tk.StringVar(value="")
        self._prof_exe = tk.StringVar(value="")
        self._prof_bottom = tk.StringVar(value="Video Seek")
        self._prof_seek = tk.StringVar(value="arrows")

    def _reload_vars_from_config(self) -> None:
        c = self.config
        self._left_en.set(c.left_enabled)
        self._right_en.set(c.right_enabled)
        self._bottom_en.set(c.bottom_enabled)
        self._top_en.set(c.top_enabled)
        self._left_act.set(ACTION_LABEL_BY_ID.get(c.left_action, "Brightness"))
        self._right_act.set(ACTION_LABEL_BY_ID.get(c.right_action, "Volume"))
        self._bottom_act.set(ACTION_LABEL_BY_ID.get(c.bottom_action, "Video Seek"))
        self._top_act.set(ACTION_LABEL_BY_ID.get(c.top_action, "Play / Pause"))
        self._left_inv.set(c.invert_left)
        self._right_inv.set(c.invert_right)
        self._bottom_inv.set(c.invert_bottom)
        self._top_inv.set(c.invert_top)
        self._left_w.set(c.left_width_pct)
        self._right_w.set(c.right_width_pct)
        self._bottom_h.set(c.bottom_height_pct)
        self._top_h.set(c.top_height_pct)
        self._slide_sens.set(c.slide_sensitivity)
        self._seek_sens.set(c.seek_sensitivity)
        self._accel_en.set(c.enable_acceleration)
        self._bright_step.set(c.brightness_step)
        self._vol_steps.set(c.volume_steps_per_tick)
        self._scroll_amt.set(c.scroll_amount)
        self._seek_mode.set(c.seek_mode)
        self._custom_back.set(c.custom_seek_back)
        self._custom_fwd.set(c.custom_seek_fwd)
        self._tap_en.set(c.enable_tap_in_zones)
        self._tap_min.set(c.tap_min_ms)
        self._tap_max.set(c.tap_max_ms)
        self._multi_en.set(c.ignore_multifinger)
        self._block_en.set(c.block_touchpad_in_edges)
        self._fullscreen_pause.set(c.pause_on_fullscreen)
        self._sync_ext.set(c.sync_external_monitors)
        self._dial_sound_en.set(c.enable_dial_sound)
        self._dial_sound_vol.set(c.dial_sound_volume)
        self._dial_sound_style.set(dict(DIAL_SOUND_STYLES).get(c.dial_sound_style, "Warm Felt (Calm Soft Tick)"))
        self._hud_en.set(c.show_hud)
        self._hud_bright_en.set(c.show_brightness_bar)
        self._hud_vol_en.set(c.show_hud_for_volume)
        self._hud_seek_en.set(c.show_hud_for_seek)
        self._hud_pos.set(c.hud_position)
        self._hud_alpha.set(c.hud_alpha)
        self._hud_dur.set(c.hud_duration_ms)
        self._start_min.set(c.start_minimized)
        self._accent.set(c.accent_color)
        for tgl in self._toggles:
            tgl.sync()
        for sld, lbl, fmt_fn in self._sliders:
            sld.sync()
            lbl.config(text=fmt_fn(float(sld._var.get())))
        self._refresh_profile_list()
        self._refresh_exclusion_list()
        self._propagate_accent()
        self._draw_pad(force=True)
        self._draw_dial(force=True)

    def _build_styles(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure(
            "TCombobox",
            fieldbackground=SURFACE,
            background="#1D2421",
            foreground=INK,
            bordercolor=HAIRLINE,
            lightcolor=SURFACE,
            darkcolor=SURFACE,
            arrowcolor=MUTED,
            padding=4,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", SURFACE)],
            foreground=[("readonly", INK)],
            bordercolor=[("focus", self.config.accent_hex())],
        )
        self.root.option_add("*TCombobox*Listbox.background", PANEL)
        self.root.option_add("*TCombobox*Listbox.foreground", INK)
        self.root.option_add("*TCombobox*Listbox.selectBackground", self.config.accent_hex())
        self.root.option_add("*TCombobox*Listbox.selectForeground", ESPRESSO)
        style.configure(
            "Dark.Vertical.TScrollbar",
            background="#262D2A",
            troughcolor=BG,
            bordercolor=BG,
            lightcolor=BG,
            darkcolor=BG,
            arrowsize=0,
            gripcount=0,
            width=7,
        )
        style.map("Dark.Vertical.TScrollbar", background=[("active", self.config.accent_hex())])

    def _build_ambient_rule(self, parent: tk.Widget) -> None:
        """Whisper-subtle 1px editorial horizon line (terracotta → teal → obsidian)."""
        bar = tk.Canvas(parent, height=2, bg=BG, highlightthickness=0, bd=0)
        bar.pack(fill="x")

        def _paint(event: Optional[tk.Event] = None) -> None:
            bar.delete("all")
            w = max(1, event.width if event else bar.winfo_width())
            steps = 48
            sw = w / steps
            for i in range(steps):
                t = i / (steps - 1)
                if t < 0.35:
                    col = _blend_hex(BG, self.config.accent_hex(), t / 0.35 * 0.65)
                elif t < 0.7:
                    col = _blend_hex(self.config.accent_hex(), SAGE, (t - 0.35) / 0.35 * 0.55)
                else:
                    col = _blend_hex(SAGE, BG, (t - 0.7) / 0.30)
                bar.create_rectangle(i * sw, 0, (i + 1) * sw + 1, 2, fill=col, width=0)

        bar.bind("<Configure>", _paint)
        self._paint_ambient = _paint
        self._ambient_bar = bar

    def _build_ui(self) -> None:
        self._build_ambient_rule(self.root)

        # Quiet editorial header
        header = tk.Frame(self.root, bg=BG, pady=18)
        header.pack(fill="x")

        tk.Label(header, text="CornerPad", fg=INK, bg=BG, font=("Georgia", 24)).pack()

        status_row = tk.Frame(header, bg=BG)
        status_row.pack(pady=(4, 14))
        self._status_dot = tk.Label(status_row, text="●", fg=MUTED, bg=BG, font=("Segoe UI", 8))
        self._status_dot.pack(side="left", padx=(0, 5))
        tk.Label(status_row, textvariable=self._status_text, fg=MUTED, bg=BG, font=("Segoe UI", 8)).pack(side="left")

        self._tabs = PillSegmentedTabs(
            header,
            TAB_ITEMS,
            self._active_tab,
            self._switch_tab,
            width=548,
            height=38,
            accent=self.config.accent_hex(),
        )
        self._tabs.pack()

        # Scrollable stage — zero cramped clipping at any window height
        self._stage_outer = tk.Frame(self.root, bg=BG)
        self._stage_outer.pack(fill="both", expand=True, padx=(36, 16), pady=(0, 4))

        self._scroll_canvas = tk.Canvas(self._stage_outer, bg=BG, highlightthickness=0, bd=0)
        self._scrollbar = ttk.Scrollbar(
            self._stage_outer,
            orient="vertical",
            command=self._scroll_canvas.yview,
            style="Dark.Vertical.TScrollbar",
        )
        self._scroll_canvas.configure(yscrollcommand=self._scrollbar.set)
        self._scrollbar.pack(side="right", fill="y", padx=(8, 0))
        self._scroll_canvas.pack(side="left", fill="both", expand=True)

        self._stage = tk.Frame(self._scroll_canvas, bg=BG)
        self._stage_window = self._scroll_canvas.create_window((0, 0), window=self._stage, anchor="nw")

        self._stage.bind(
            "<Configure>",
            lambda _e: self._scroll_canvas.configure(scrollregion=self._scroll_canvas.bbox("all")),
        )
        self._scroll_canvas.bind(
            "<Configure>",
            lambda e: self._scroll_canvas.itemconfigure(self._stage_window, width=e.width),
        )
        self.root.bind_all("<MouseWheel>", self._on_mousewheel)

        self._pages: dict[str, tk.Frame] = {key: tk.Frame(self._stage, bg=BG) for key, _ in TAB_ITEMS}
        self._build_map_tab(self._pages["map"])
        self._build_sens_tab(self._pages["sens"])
        self._build_profiles_tab(self._pages["prof"])
        self._build_hud_tab(self._pages["hud"])
        self._build_excl_tab(self._pages["excl"])
        self._pages[self._active_tab].pack(fill="both", expand=True)

        # Quiet hairline divider above bottom dock
        tk.Frame(self.root, height=1, bg=ROW_DIV).pack(fill="x", padx=36)

        bar = tk.Frame(self.root, bg=BG, pady=14)
        bar.pack(fill="x", padx=36)

        left_pills = tk.Frame(bar, bg=BG)
        left_pills.pack(side="left")
        self._toggle_pill = PillButton(
            left_pills,
            "Active" if self.config.enabled else "Paused",
            self._toggle_enabled,
            variant="primary" if self.config.enabled else "secondary",
            width=92,
            height=34,
            accent=self.config.accent_hex(),
        )
        self._toggle_pill.pack(side="left", padx=(0, 8))
        PillButton(
            left_pills,
            "Calibrate",
            self._open_calibration_wizard,
            variant="secondary",
            width=96,
            height=34,
        ).pack(side="left")

        right_pills = tk.Frame(bar, bg=BG)
        right_pills.pack(side="right")
        for label, cmd, w in [
            ("Reset", self._reset_defaults, 56),
            ("Export", self._export_config, 60),
            ("Import", self._import_config, 60),
            ("Tray", self._minimize_to_tray, 48),
            ("Quit", self._quit_app, 48),
        ]:
            PillButton(
                right_pills, label, cmd, variant="ghost", width=w, height=30, font=("Segoe UI", 8)
            ).pack(side="left", padx=(3, 0))

    def _on_mousewheel(self, event: tk.Event) -> None:
        if isinstance(event.widget, tk.Listbox):
            return
        bbox = self._scroll_canvas.bbox("all")
        if not bbox:
            return
        if (bbox[3] - bbox[1]) <= self._scroll_canvas.winfo_height() + 2:
            return
        delta = int(-1 * (event.delta / 120))
        if delta != 0:
            self._scroll_canvas.yview_scroll(delta, "units")

    def _switch_tab(self, key: str) -> None:
        if key == self._active_tab:
            return
        self._pages[self._active_tab].pack_forget()
        self._active_tab = key
        self._pages[key].pack(fill="both", expand=True)
        self._scroll_canvas.update_idletasks()
        self._scroll_canvas.configure(scrollregion=self._scroll_canvas.bbox("all"))
        self._scroll_canvas.yview_moveto(0.0)

    def _card(self, parent: tk.Widget, eyebrow: str) -> tk.Frame:
        outer = tk.Frame(
            parent,
            bg=PANEL,
            padx=20,
            pady=14,
            highlightthickness=1,
            highlightbackground=HAIRLINE,
        )
        outer.pack(fill="x", pady=(0, 10))
        lbl = tk.Label(
            outer,
            text=eyebrow,
            fg=self.config.accent_hex(),
            bg=PANEL,
            font=("Segoe UI", 7, "bold"),
        )
        lbl.pack(anchor="w", pady=(0, 8))
        self._eyebrows.append(lbl)
        return outer

    def _divider(self, parent: tk.Widget) -> None:
        tk.Frame(parent, height=1, bg=ROW_DIV).pack(fill="x", pady=6)

    def _toggle_row(
        self,
        parent: tk.Widget,
        title: str,
        var: tk.BooleanVar,
        command: Callable[[], None],
        *,
        subtitle: str = "",
        divider: bool = True,
    ) -> tk.Frame:
        row = tk.Frame(parent, bg=PANEL)
        row.pack(fill="x", pady=3)
        text_col = tk.Frame(row, bg=PANEL)
        text_col.pack(side="left", fill="x", expand=True)
        lbl = tk.Label(text_col, text=title, fg=INK_SOFT, bg=PANEL, font=("Segoe UI", 9), anchor="w")
        lbl.pack(anchor="w")
        if subtitle:
            tk.Label(text_col, text=subtitle, fg=MUTED, bg=PANEL, font=("Segoe UI", 8), anchor="w").pack(anchor="w")
        tgl = MinimalToggle(row, var, command, bg_canvas=PANEL, accent=self.config.accent_hex())
        tgl.pack(side="right", padx=(12, 0))
        self._toggles.append(tgl)
        lbl.bind("<ButtonRelease-1>", lambda _e: tgl._toggle())
        if divider:
            self._divider(parent)
        return row

    def _build_map_tab(self, parent: tk.Frame) -> None:
        hero = tk.Frame(parent, bg=BG, pady=8)
        hero.pack(fill="x")

        hero_inner = tk.Frame(hero, bg=BG)
        hero_inner.pack()

        self._dial_canvas = tk.Canvas(hero_inner, width=68, height=68, bg=BG, highlightthickness=0, bd=0)
        self._dial_canvas.pack(side="left", padx=(0, 16))

        text_box = tk.Frame(hero_inner, bg=BG)
        text_box.pack(side="left")
        self._eyebrow_status = tk.Label(
            text_box,
            text="ACTIVE" if self.config.enabled else "PAUSED",
            fg=self.config.accent_hex() if self.config.enabled else MUTED,
            bg=BG,
            font=("Segoe UI", 7, "bold"),
        )
        self._eyebrow_status.pack(anchor="w")
        tk.Label(
            text_box,
            textvariable=self._last_action_text,
            fg=INK,
            bg=BG,
            font=("Georgia", 19),
        ).pack(anchor="w", pady=(1, 0))
        self._draw_dial(force=True)

        pad_card = self._card(parent, "LIVE EDGE MAP")
        self._canvas_w = 532
        self._canvas_h = 248
        self._canvas = tk.Canvas(
            pad_card,
            width=self._canvas_w,
            height=self._canvas_h,
            bg=SURFACE,
            highlightthickness=0,
            bd=0,
        )
        self._canvas.pack(pady=(2, 2))

        assign_card = self._card(parent, "EDGE ASSIGNMENTS")
        action_labels = [lbl for _, lbl in ALL_ACTIONS]
        rows = [
            ("Left edge", "vertical", self._left_en, self._left_act, self._left_inv),
            ("Right edge", "vertical", self._right_en, self._right_act, self._right_inv),
            ("Bottom edge", "horizontal", self._bottom_en, self._bottom_act, self._bottom_inv),
            ("Top edge", "horizontal", self._top_en, self._top_act, self._top_inv),
        ]
        for idx, (label, axis, en_var, act_var, inv_var) in enumerate(rows):
            row = tk.Frame(assign_card, bg=PANEL)
            row.pack(fill="x", pady=4)
            tgl = MinimalToggle(row, en_var, self._apply_and_save, bg_canvas=PANEL, accent=self.config.accent_hex())
            tgl.pack(side="left", padx=(0, 12))
            self._toggles.append(tgl)

            tk.Label(row, text=label, fg=INK_SOFT, bg=PANEL, font=("Segoe UI", 9), width=11, anchor="w").pack(side="left")
            tk.Label(row, text=axis, fg=DIM, bg=PANEL, font=("Segoe UI", 8), width=9, anchor="w").pack(side="left")

            inv_lbl = tk.Label(
                row,
                text="⇄ Inv",
                fg=self.config.accent_hex() if inv_var.get() else DIM,
                bg="#1F2623" if inv_var.get() else PANEL,
                font=("Segoe UI", 8, "bold"),
                cursor="hand2",
                padx=7,
                pady=2,
            )
            inv_lbl.pack(side="right", padx=(8, 0))

            def _toggle_inv(_e: tk.Event, v: tk.BooleanVar = inv_var, l: tk.Label = inv_lbl) -> None:
                v.set(not v.get())
                l.config(
                    fg=self.config.accent_hex() if v.get() else DIM,
                    bg="#1F2623" if v.get() else PANEL,
                )
                self._apply_and_save()

            inv_lbl.bind("<ButtonRelease-1>", _toggle_inv)
            inv_lbl._bound_var = inv_var  # type: ignore[attr-defined]
            if not hasattr(self, "_inv_labels"):
                self._inv_labels: list[tuple[tk.Label, tk.BooleanVar]] = []
            self._inv_labels.append((inv_lbl, inv_var))

            combo = ttk.Combobox(row, textvariable=act_var, values=action_labels, state="readonly", width=16)
            combo.pack(side="right")
            combo.bind("<<ComboboxSelected>>", lambda _e: self._apply_and_save())
            if idx < len(rows) - 1:
                self._divider(assign_card)

    def _build_sens_tab(self, parent: tk.Frame) -> None:
        zone_card = self._card(parent, "ZONE GEOMETRY")
        self._add_slider(zone_card, "Left edge width", self._left_w, 8, 35, "{:.0f}%")
        self._add_slider(zone_card, "Right edge width", self._right_w, 8, 35, "{:.0f}%")
        self._add_slider(zone_card, "Bottom edge height", self._bottom_h, 12, 42, "{:.0f}%")
        self._add_slider(zone_card, "Top edge height", self._top_h, 8, 28, "{:.0f}%")

        step_card = self._card(parent, "FEEL & RESPONSE")
        self._toggle_row(
            step_card,
            "Velocity acceleration",
            self._accel_en,
            self._apply_and_save,
            subtitle="Slow slides stay precise · quick flicks jump up to 3×",
        )
        self._add_slider(step_card, "Vertical slide step", self._slide_sens, 0.015, 0.14, "{:.3f}")
        self._add_slider(step_card, "Horizontal seek step", self._seek_sens, 0.015, 0.14, "{:.3f}")
        self._add_slider(step_card, "Brightness step", self._bright_step, 1, 20, "{:.0f}%", is_int=True)
        self._add_slider(step_card, "Volume ticks per step", self._vol_steps, 1, 5, "{:.0f}", is_int=True)
        self._add_slider(step_card, "Scroll delta", self._scroll_amt, 40, 360, "{:.0f}", is_int=True)

        keys_card = self._card(parent, "VIDEO SEEK KEYS")
        options = [
            ("arrows", "Arrows (← / →)"),
            ("jl", "J / L (±10s)"),
            ("shift_arrows", "Shift + Arrows"),
            ("custom", "Custom"),
        ]
        self._seek_mode_btns: list[tuple[str, PillButton]] = []
        row = tk.Frame(keys_card, bg=PANEL)
        row.pack(fill="x", pady=(2, 8))
        for val, lbl in options:
            btn = PillButton(
                row,
                lbl,
                lambda v=val: self._set_seek_mode(v),
                variant="primary" if self._seek_mode.get() == val else "secondary",
                width=max(76, len(lbl) * 7 + 22),
                height=30,
                bg_canvas=PANEL,
                font=("Segoe UI", 8, "bold"),
                accent=self.config.accent_hex(),
            )
            btn.pack(side="left", padx=(0, 6))
            self._seek_mode_btns.append((val, btn))

        custom_row = tk.Frame(keys_card, bg=PANEL)
        custom_row.pack(fill="x", pady=(2, 0))
        tk.Label(custom_row, text="Custom keys", fg=MUTED, bg=PANEL, font=("Segoe UI", 8)).pack(side="left", padx=(0, 12))
        tk.Label(custom_row, text="Back", fg=DIM, bg=PANEL, font=("Segoe UI", 8)).pack(side="left")
        b_entry = self._entry(custom_row, self._custom_back, width=7)
        b_entry.pack(side="left", padx=(6, 14), ipady=3)
        tk.Label(custom_row, text="Forward", fg=DIM, bg=PANEL, font=("Segoe UI", 8)).pack(side="left")
        f_entry = self._entry(custom_row, self._custom_fwd, width=7)
        f_entry.pack(side="left", padx=6, ipady=3)
        b_entry.bind("<KeyRelease>", lambda _e: self._apply_and_save())
        f_entry.bind("<KeyRelease>", lambda _e: self._apply_and_save())

    def _build_profiles_tab(self, parent: tk.Frame) -> None:
        card = self._card(parent, "PER-APP PROFILES")
        tk.Label(
            card,
            text="Automatically switch your edge actions and seek shortcuts based on the focused app.",
            fg=MUTED,
            bg=PANEL,
            font=("Segoe UI", 8),
            wraplength=520,
            justify="left",
        ).pack(anchor="w", pady=(0, 10))

        btn_row = tk.Frame(card, bg=PANEL)
        btn_row.pack(fill="x", pady=(0, 10))
        p_btn = PillButton(
            btn_row, "Load presets", self._load_recommended_profiles,
            variant="primary", width=108, height=30, bg_canvas=PANEL,
            font=("Segoe UI", 8, "bold"), accent=self.config.accent_hex(),
        )
        p_btn.pack(side="left")
        self._accent_pills.append(p_btn)
        PillButton(
            btn_row, "Use active app", self._fill_active_profile_exe,
            variant="secondary", width=112, height=30, bg_canvas=PANEL, font=("Segoe UI", 8, "bold"),
        ).pack(side="left", padx=8)

        add_row = tk.Frame(card, bg=PANEL)
        add_row.pack(fill="x", pady=(0, 10))
        self._entry(add_row, self._prof_exe, width=16).pack(side="left", ipady=4, padx=(0, 6))
        ttk.Combobox(add_row, textvariable=self._prof_bottom, values=[lbl for _, lbl in ALL_ACTIONS], state="readonly", width=15).pack(side="left", padx=(0, 6))
        ttk.Combobox(add_row, textvariable=self._prof_seek, values=["arrows", "jl", "shift_arrows", "custom"], state="readonly", width=11).pack(side="left", padx=(0, 6))
        PillButton(add_row, "Save", self._save_profile, variant="secondary", width=62, height=30, bg_canvas=PANEL, font=("Segoe UI", 8, "bold")).pack(side="right")

        self._prof_list = self._listbox(card, height=8, font=("Consolas", 9))
        self._prof_list.pack(fill="x", pady=(0, 8))
        self._refresh_profile_list()

        PillButton(card, "Remove selected", self._remove_profile, variant="ghost", width=124, height=28, bg_canvas=PANEL, font=("Segoe UI", 8)).pack(anchor="e")

    def _build_hud_tab(self, parent: tk.Frame) -> None:
        sound_card = self._card(parent, "ROTARY DIAL SOUND")
        s_top = tk.Frame(sound_card, bg=PANEL)
        s_top.pack(fill="x", pady=(0, 6))
        text_col = tk.Frame(s_top, bg=PANEL)
        text_col.pack(side="left", fill="x", expand=True)
        tk.Label(text_col, text="Tactile dial sound", fg=INK_SOFT, bg=PANEL, font=("Segoe UI", 9)).pack(anchor="w")
        tk.Label(text_col, text="Soft 48 kHz stereo detent on every gesture step", fg=MUTED, bg=PANEL, font=("Segoe UI", 8)).pack(anchor="w")
        s_tgl = MinimalToggle(s_top, self._dial_sound_en, self._apply_and_save, bg_canvas=PANEL, accent=self.config.accent_hex())
        s_tgl.pack(side="right", padx=(10, 0))
        self._toggles.append(s_tgl)
        PillButton(
            s_top, "Test", lambda: self.actions.dial_sound.play("volume", 1, force=True),
            variant="secondary", width=62, height=28, bg_canvas=PANEL, font=("Segoe UI", 8, "bold"),
        ).pack(side="right")

        self._divider(sound_card)
        style_row = tk.Frame(sound_card, bg=PANEL)
        style_row.pack(fill="x", pady=(2, 6))
        tk.Label(style_row, text="Voice", fg=INK_SOFT, bg=PANEL, font=("Segoe UI", 9), width=18, anchor="w").pack(side="left")
        st_cb = ttk.Combobox(style_row, textvariable=self._dial_sound_style, values=[lbl for _, lbl in DIAL_SOUND_STYLES], state="readonly", width=27)
        st_cb.pack(side="right")
        st_cb.bind("<<ComboboxSelected>>", lambda _e: (self._apply_and_save(), self.actions.dial_sound.play("volume", 1, force=True)))
        self._add_slider(sound_card, "Volume", self._dial_sound_vol, 0.10, 1.00, "{:.0%}", scale_mul=100)

        hud_card = self._card(parent, "ON-SCREEN DISPLAY")
        self._toggle_row(hud_card, "Scroll / Tabs / Media HUD", self._hud_en, self._apply_and_save)
        self._toggle_row(hud_card, "Seek flyout", self._hud_seek_en, self._apply_and_save)
        self._toggle_row(hud_card, "Brightness bar", self._hud_bright_en, self._apply_and_save)
        self._toggle_row(hud_card, "Volume bar", self._hud_vol_en, self._apply_and_save, subtitle="Off = silent Core Audio with no Windows flyout")

        pos_row = tk.Frame(hud_card, bg=PANEL)
        pos_row.pack(fill="x", pady=(2, 4))
        tk.Label(pos_row, text="Position", fg=INK_SOFT, bg=PANEL, font=("Segoe UI", 9), width=18, anchor="w").pack(side="left")
        pos_cb = ttk.Combobox(pos_row, textvariable=self._hud_pos, values=HUD_POSITIONS, state="readonly", width=16)
        pos_cb.pack(side="left", padx=4)
        pos_cb.bind("<<ComboboxSelected>>", lambda _e: self._apply_and_save())
        PillButton(pos_row, "Preview", lambda: self.hud.show("BRIGHTNESS", "Brightness  72%", 72), variant="secondary", width=76, height=28, bg_canvas=PANEL, font=("Segoe UI", 8, "bold")).pack(side="right")
        self._add_slider(hud_card, "Opacity", self._hud_alpha, 0.40, 1.00, "{:.0%}", scale_mul=100)
        self._add_slider(hud_card, "Duration", self._hud_dur, 400, 3000, "{:.0f} ms", is_int=True)

        theme_card = self._card(parent, "ACCENT")
        t_row = tk.Frame(theme_card, bg=PANEL)
        t_row.pack(fill="x", pady=2)
        self._swatch_canvases: dict[str, tk.Canvas] = {}
        for name, hex_code in ACCENT_THEMES.items():
            sw = tk.Canvas(t_row, width=84, height=28, bg=PANEL, highlightthickness=0, bd=0, cursor="hand2")
            sw.pack(side="left", padx=(0, 6))
            sw.bind("<ButtonRelease-1>", lambda _e, n=name: self._set_accent(n))
            self._swatch_canvases[name] = sw
        self._draw_accent_swatches()

        beh_card = self._card(parent, "SYSTEM")
        self._toggle_row(beh_card, "Ignore 2+ finger gestures", self._multi_en, self._apply_and_save)
        self._toggle_row(beh_card, "Freeze cursor & clicks in edges", self._block_en, self._apply_and_save)
        self._toggle_row(beh_card, "Auto-pause in fullscreen apps", self._fullscreen_pause, self._apply_and_save)
        self._toggle_row(beh_card, "Sync external monitor brightness (DDC/CI)", self._sync_ext, self._apply_and_save)
        self._toggle_row(beh_card, "Start minimized to tray", self._start_min, self._apply_and_save)
        self._toggle_row(beh_card, "Launch with Windows", self._autostart, self._toggle_autostart, divider=False)

    def _build_excl_tab(self, parent: tk.Frame) -> None:
        info_card = self._card(parent, "APP EXCLUSIONS")
        tk.Label(
            info_card,
            text="CornerPad stays completely quiet whenever a listed executable is in the foreground.",
            fg=MUTED,
            bg=PANEL,
            font=("Segoe UI", 8),
            wraplength=520,
            justify="left",
        ).pack(anchor="w", pady=(0, 10))

        live_row = tk.Frame(info_card, bg=PANEL)
        live_row.pack(fill="x", pady=(0, 10))
        tk.Label(live_row, text="Focused:", fg=MUTED, bg=PANEL, font=("Segoe UI", 8)).pack(side="left", padx=(0, 6))
        tk.Label(live_row, textvariable=self._active_app_text, fg=CYAN, bg=PANEL, font=("Consolas", 9, "bold")).pack(side="left")
        a_btn = PillButton(
            live_row, "Exclude focused", self._add_active_app,
            variant="primary", width=116, height=30, bg_canvas=PANEL,
            font=("Segoe UI", 8, "bold"), accent=self.config.accent_hex(),
        )
        a_btn.pack(side="right")
        self._accent_pills.append(a_btn)

        add_row = tk.Frame(info_card, bg=PANEL)
        add_row.pack(fill="x", pady=(0, 10))
        entry = self._entry(add_row, self._excl_entry)
        entry.pack(side="left", fill="x", expand=True, padx=(0, 8), ipady=4)
        entry.bind("<Return>", lambda _e: self._add_exclusion())
        PillButton(add_row, "Add", self._add_exclusion, variant="secondary", width=64, height=30, bg_canvas=PANEL, font=("Segoe UI", 8, "bold")).pack(side="right")

        self._excl_list = self._listbox(info_card, height=9, font=("Consolas", 9))
        self._excl_list.pack(fill="x", pady=(0, 8))
        self._refresh_exclusion_list()

        PillButton(info_card, "Remove selected", self._remove_exclusion, variant="ghost", width=124, height=28, bg_canvas=PANEL, font=("Segoe UI", 8)).pack(anchor="e")

    def _entry(self, parent: tk.Widget, var: tk.StringVar, width: int = 0) -> tk.Entry:
        kw = {"width": width} if width else {}
        return tk.Entry(
            parent,
            textvariable=var,
            bg=SURFACE,
            fg=INK,
            insertbackground=INK,
            relief="flat",
            highlightthickness=1,
            highlightbackground=HAIRLINE,
            highlightcolor=self.config.accent_hex(),
            font=("Consolas", 9),
            **kw,
        )

    def _listbox(self, parent: tk.Widget, height: int, font: tuple) -> tk.Listbox:
        return tk.Listbox(
            parent,
            height=height,
            bg=SURFACE,
            fg=INK_SOFT,
            selectbackground=self.config.accent_hex(),
            selectforeground=ESPRESSO,
            relief="flat",
            highlightthickness=1,
            highlightbackground=HAIRLINE,
            activestyle="none",
            font=font,
        )

    def _add_slider(
        self,
        parent: tk.Widget,
        label: str,
        var: tk.Variable,
        lo: float,
        hi: float,
        fmt: str,
        is_int: bool = False,
        scale_mul: float = 1.0,
    ) -> None:
        row = tk.Frame(parent, bg=PANEL)
        row.pack(fill="x", pady=4)
        tk.Label(row, text=label, fg=INK_SOFT, bg=PANEL, font=("Segoe UI", 9), width=20, anchor="w").pack(side="left")

        def _format(val: float) -> str:
            if "%" in fmt and scale_mul == 100:
                return fmt.format(val)
            return fmt.format(int(round(val)) if is_int else val)

        val_lbl = tk.Label(
            row,
            text=_format(float(var.get())),
            fg=INK,
            bg="#1D2421",
            font=("Consolas", 8, "bold"),
            width=8,
            anchor="e",
            padx=6,
            pady=2,
        )
        val_lbl.pack(side="right", padx=(8, 0))

        def _changed(val: float) -> None:
            val_lbl.config(text=_format(val))
            self._apply_and_save(debounce_save=True)

        sld = MinimalSlider(
            row, var, lo, hi, _changed,
            bg_canvas=PANEL,
            accent=self.config.accent_hex(),
            is_int=is_int,
            on_release=self._flush_save,
        )
        sld.pack(side="left", fill="x", expand=True, padx=4)
        self._sliders.append((sld, val_lbl, _format))

    def _draw_accent_swatches(self) -> None:
        active = self._accent.get()
        for name, sw in self._swatch_canvases.items():
            sw.delete("all")
            hx = ACCENT_THEMES[name]
            is_sel = name == active
            draw_rounded_rect(
                sw, 1, 1, 83, 27, 13,
                fill="#1E2522" if is_sel else PANEL,
                outline=hx if is_sel else HAIRLINE,
                width=1.5 if is_sel else 1,
            )
            sw.create_oval(9, 9, 19, 19, fill=hx, width=0)
            sw.create_text(50, 14, text=name.capitalize(), fill=INK if is_sel else MUTED, font=("Segoe UI", 8, "bold" if is_sel else "normal"))

    def _set_accent(self, name: str) -> None:
        self._accent.set(name)
        self._apply_and_save()

    def _set_seek_mode(self, mode: str) -> None:
        self._seek_mode.set(mode)
        self._apply_and_save()

    def _propagate_accent(self) -> None:
        acc = self.config.accent_hex()
        self._tabs.set_accent(acc)
        for tgl in self._toggles:
            tgl.set_accent(acc)
        for sld, _lbl, _fmt in self._sliders:
            sld.set_accent(acc)
        for eb in self._eyebrows:
            eb.config(fg=acc)
        for pill in self._accent_pills:
            pill.configure_pill(accent=acc)
        if hasattr(self, "_seek_mode_btns"):
            cur_mode = self._seek_mode.get()
            for val, btn in self._seek_mode_btns:
                btn.configure_pill(variant="primary" if val == cur_mode else "secondary", accent=acc)
        if hasattr(self, "_swatch_canvases"):
            self._draw_accent_swatches()
        if hasattr(self, "_inv_labels"):
            for lbl, var in self._inv_labels:
                lbl.config(
                    fg=acc if var.get() else DIM,
                    bg="#1F2623" if var.get() else PANEL,
                )
        if hasattr(self, "_prof_list"):
            self._prof_list.config(selectbackground=acc)
        if hasattr(self, "_excl_list"):
            self._excl_list.config(selectbackground=acc)
        if hasattr(self, "_paint_ambient"):
            self._paint_ambient()
        self._sync_toggle_button()
        self._draw_dial(force=True)

    def _schedule_save(self) -> None:
        if self._save_after_id:
            try:
                self.root.after_cancel(self._save_after_id)
            except Exception:
                pass
        self._save_after_id = self.root.after(180, self._flush_save)

    def _flush_save(self) -> None:
        if self._save_after_id:
            try:
                self.root.after_cancel(self._save_after_id)
            except Exception:
                pass
            self._save_after_id = None
        self.config.save()

    def _apply_and_save(self, debounce_save: bool = False) -> None:
        c = self.config
        c.left_enabled = bool(self._left_en.get())
        c.right_enabled = bool(self._right_en.get())
        c.bottom_enabled = bool(self._bottom_en.get())
        c.top_enabled = bool(self._top_en.get())

        c.left_action = ACTION_ID_BY_LABEL.get(self._left_act.get(), c.left_action)
        c.right_action = ACTION_ID_BY_LABEL.get(self._right_act.get(), c.right_action)
        c.bottom_action = ACTION_ID_BY_LABEL.get(self._bottom_act.get(), c.bottom_action)
        c.top_action = ACTION_ID_BY_LABEL.get(self._top_act.get(), c.top_action)

        c.invert_left = bool(self._left_inv.get())
        c.invert_right = bool(self._right_inv.get())
        c.invert_bottom = bool(self._bottom_inv.get())
        c.invert_top = bool(self._top_inv.get())

        c.left_width_pct = round(float(self._left_w.get()), 1)
        c.right_width_pct = round(float(self._right_w.get()), 1)
        c.bottom_height_pct = round(float(self._bottom_h.get()), 1)
        c.top_height_pct = round(float(self._top_h.get()), 1)
        c.slide_sensitivity = round(float(self._slide_sens.get()), 3)
        c.seek_sensitivity = round(float(self._seek_sens.get()), 3)
        c.enable_acceleration = bool(self._accel_en.get())
        c.brightness_step = int(round(float(self._bright_step.get())))
        c.volume_steps_per_tick = int(round(float(self._vol_steps.get())))
        c.scroll_amount = int(round(float(self._scroll_amt.get())))

        c.seek_mode = self._seek_mode.get()
        c.custom_seek_back = self._custom_back.get().strip() or "j"
        c.custom_seek_fwd = self._custom_fwd.get().strip() or "l"

        c.enable_tap_in_zones = bool(self._tap_en.get())
        c.tap_min_ms = int(round(float(self._tap_min.get())))
        c.tap_max_ms = max(c.tap_min_ms + 50, int(round(float(self._tap_max.get()))))
        c.ignore_multifinger = bool(self._multi_en.get())
        c.block_touchpad_in_edges = bool(self._block_en.get())
        c.pause_on_fullscreen = bool(self._fullscreen_pause.get())
        c.sync_external_monitors = bool(self._sync_ext.get())
        c.enable_dial_sound = bool(self._dial_sound_en.get())
        c.dial_sound_volume = round(float(self._dial_sound_vol.get()), 2)
        rev_styles = {lbl: sid for sid, lbl in DIAL_SOUND_STYLES}
        c.dial_sound_style = rev_styles.get(self._dial_sound_style.get(), "felt")
        self.actions.sync_external_monitors = c.sync_external_monitors
        self.actions.dial_sound.configure(c.enable_dial_sound, c.dial_sound_volume, c.dial_sound_style)
        self.mouse_blocker.set_enabled(c.block_touchpad_in_edges)

        c.show_hud = bool(self._hud_en.get())
        c.show_brightness_bar = bool(self._hud_bright_en.get())
        c.show_hud_for_volume = bool(self._hud_vol_en.get())
        c.show_hud_for_seek = bool(self._hud_seek_en.get())
        c.hud_position = self._hud_pos.get()
        c.hud_alpha = round(float(self._hud_alpha.get()), 2)
        c.hud_duration_ms = int(round(float(self._hud_dur.get())))

        c.start_minimized = bool(self._start_min.get())
        accent_changed = c.accent_color != self._accent.get()
        c.accent_color = self._accent.get()
        if debounce_save:
            self._schedule_save()
        else:
            self._flush_save()

        if accent_changed:
            self._propagate_accent()
        else:
            if hasattr(self, "_seek_mode_btns"):
                for val, btn in self._seek_mode_btns:
                    btn.configure_pill(variant="primary" if val == c.seek_mode else "secondary", accent=c.accent_hex())
            self._sync_toggle_button()
        self._draw_pad()

    def _toggle_autostart(self) -> None:
        try:
            set_autostart(bool(self._autostart.get()))
        except Exception as err:
            messagebox.showerror("Autostart Error", str(err))
            self._autostart.set(is_autostart_enabled())
            for tgl in self._toggles:
                tgl.sync()

    def _refresh_profile_list(self) -> None:
        if not hasattr(self, "_prof_list"):
            return
        self._prof_list.delete(0, "end")
        self._prof_keys = []
        for p in sorted(self.config.app_profiles, key=lambda x: str(x.get("exe", ""))):
            exe = str(p.get("exe", "?"))
            self._prof_keys.append(exe.lower())
            bot = ACTION_LABEL_BY_ID.get(str(p.get("bottom_action", "seek")), str(p.get("bottom_action", "seek")))
            sk = p.get("seek_mode", "arrows")
            self._prof_list.insert("end", f"  {exe:<20} {bot:<18} seek: {sk}")

    def _load_recommended_profiles(self) -> None:
        existing = {str(p.get("exe", "")).lower() for p in self.config.app_profiles}
        for preset in RECOMMENDED_APP_PROFILES:
            if preset["exe"].lower() not in existing:
                self.config.app_profiles.append(dict(preset))
        self.config.save()
        self._refresh_profile_list()

    def _fill_active_profile_exe(self) -> None:
        exe = get_foreground_exe()
        if exe and exe not in ("python.exe", "pythonw.exe", "cornerpadstudio.exe"):
            self._prof_exe.set(exe)

    def _save_profile(self) -> None:
        exe = self._prof_exe.get().strip().lower()
        if not exe:
            return
        if not exe.endswith(".exe"):
            exe += ".exe"
        bottom_act = ACTION_ID_BY_LABEL.get(self._prof_bottom.get(), "seek")
        prof = {
            "exe": exe,
            "left_action": self.config.left_action,
            "right_action": self.config.right_action,
            "bottom_action": bottom_act,
            "top_action": self.config.top_action,
            "seek_mode": self._prof_seek.get(),
        }
        self.config.app_profiles = [p for p in self.config.app_profiles if str(p.get("exe", "")).lower() != exe]
        self.config.app_profiles.append(prof)
        self.config.save()
        self._prof_exe.set("")
        self._refresh_profile_list()

    def _remove_profile(self) -> None:
        sel = self._prof_list.curselection()
        if not sel:
            return
        idx = sel[0]
        if idx < len(self._prof_keys):
            exe = self._prof_keys[idx]
        else:
            return
        self.config.app_profiles = [p for p in self.config.app_profiles if str(p.get("exe", "")).lower() != exe]
        self.config.save()
        self._refresh_profile_list()

    def _refresh_exclusion_list(self) -> None:
        if not hasattr(self, "_excl_list"):
            return
        self._excl_list.delete(0, "end")
        for exe in sorted(self.config.excluded_apps):
            self._excl_list.insert("end", f"  {exe}")

    def _add_exclusion(self, exe_override: Optional[str] = None) -> None:
        exe = (exe_override or self._excl_entry.get()).strip().lower()
        if not exe:
            return
        if not exe.endswith(".exe"):
            exe += ".exe"
        if exe not in {e.lower() for e in self.config.excluded_apps}:
            self.config.excluded_apps.append(exe)
            self.config.save()
            self._refresh_exclusion_list()
        self._excl_entry.set("")

    def _add_active_app(self) -> None:
        exe = get_foreground_exe()
        if exe and exe not in ("python.exe", "pythonw.exe", "cornerpadstudio.exe"):
            self._add_exclusion(exe)

    def _remove_exclusion(self) -> None:
        sel = self._excl_list.curselection()
        if not sel:
            return
        target = self._excl_list.get(sel[0]).strip()
        self.config.excluded_apps = [e for e in self.config.excluded_apps if e.lower() != target.lower()]
        self.config.save()
        self._refresh_exclusion_list()

    def _reset_defaults(self) -> None:
        if messagebox.askyesno("Reset Settings", "Reset all CornerPad settings to defaults?"):
            self.config = CornerPadConfig.reset_defaults()
            self.engine.config = self.config
            self.hud._config = self.config
            self.actions.sync_external_monitors = self.config.sync_external_monitors
            self.actions.dial_sound.configure(
                self.config.enable_dial_sound,
                self.config.dial_sound_volume,
                self.config.dial_sound_style,
            )
            self._reload_vars_from_config()

    def _export_config(self) -> None:
        path = filedialog.asksaveasfilename(
            title="Export CornerPad Settings",
            defaultextension=".json",
            filetypes=[("JSON files", "*.json")],
            initialfile="cornerpad-profile.json",
        )
        if path:
            self.config.export_to(path)

    def _import_config(self) -> None:
        path = filedialog.askopenfilename(
            title="Import CornerPad Settings",
            filetypes=[("JSON files", "*.json")],
        )
        if path:
            loaded = CornerPadConfig.load(path)
            loaded.save()
            self.config = loaded
            self.engine.config = self.config
            self.hud._config = self.config
            self.actions.sync_external_monitors = loaded.sync_external_monitors
            self.actions.dial_sound.configure(
                loaded.enable_dial_sound,
                loaded.dial_sound_volume,
                loaded.dial_sound_style,
            )
            self._reload_vars_from_config()

    def _on_touch_sample(self, sample: TouchSample) -> None:
        action = self.engine.process(sample)
        self.mouse_blocker.set_active(self.engine.is_suppressing())
        self._ui_queue.put(("touch", sample.x, sample.y, sample.tip_down, action))

    def _queue_hud(self, kind: str, text: str, percent: Optional[int]) -> None:
        self._ui_queue.put(("hud", kind, text, percent))

    def _toggle_enabled(self) -> None:
        self.config.enabled = not self.config.enabled
        if not self.config.enabled:
            self.mouse_blocker.set_active(False)
        self.config.save()
        self._sync_toggle_button()

    def _toggle_from_tray(self) -> bool:
        self.config.enabled = not self.config.enabled
        if not self.config.enabled:
            self.mouse_blocker.set_active(False)
        self.config.save()
        self._ui_queue.put(("enabled_sync",))
        return self.config.enabled

    def _sync_toggle_button(self) -> None:
        acc = self.config.accent_hex()
        if self.config.enabled:
            self._toggle_pill.configure_pill(text="Active", variant="primary", accent=acc)
            self._eyebrow_status.config(text="ACTIVE", fg=acc)
        else:
            self._toggle_pill.configure_pill(text="Paused", variant="secondary", accent=acc)
            self._eyebrow_status.config(text="PAUSED", fg=MUTED)

    def _draw_pad(self, force: bool = False) -> None:
        c = self._canvas
        w, h = self._canvas_w, self._canvas_h
        pad = 6
        ix1, iy1, ix2, iy2 = pad, pad, w - pad, h - pad
        iw, ih = ix2 - ix1, iy2 - iy1

        dot_px = (
            (int(round(ix1 + self._last_dot_xy[0] * iw)), int(round(iy1 + self._last_dot_xy[1] * ih)), True)
            if (self._last_dot_xy and self._last_dot_xy[2])
            else None
        )
        active_zone = self.engine.active_zone()
        cfg = self.config
        sig = (
            dot_px, active_zone, cfg.left_width_pct, cfg.right_width_pct, cfg.bottom_height_pct, cfg.top_height_pct,
            cfg.left_enabled, cfg.right_enabled, cfg.bottom_enabled, cfg.top_enabled,
            cfg.left_action, cfg.right_action, cfg.bottom_action, cfg.top_action,
            cfg.invert_left, cfg.invert_right, cfg.invert_bottom, cfg.invert_top, cfg.accent_color,
        )
        if not force and sig == self._last_pad_sig:
            return
        self._last_pad_sig = sig

        c.delete("all")
        draw_rounded_rect(c, 1, 1, w - 1, h - 1, 12, fill=SURFACE, outline=HAIRLINE, width=1)

        lw = iw * (cfg.left_width_pct / 100.0)
        rw = iw * (cfg.right_width_pct / 100.0)
        bh = ih * (cfg.bottom_height_pct / 100.0)
        th = ih * (cfg.top_height_pct / 100.0) if cfg.top_enabled else 0.0
        split_y = iy2 - bh

        def _short(act_id: str, width_px: float) -> str:
            full = ACTION_LABEL_BY_ID.get(act_id, "Off")
            if width_px >= 66:
                return full
            return {
                "brightness": "BRT",
                "volume": "VOL",
                "seek": "SEEK",
                "scroll": "SCRL",
                "tabs": "TABS",
                "media_play": "PLAY",
                "mute": "MUTE",
                "media_track": "TRK",
                "alt_tab": "ALT",
                "task_view": "VIEW",
                "none": "OFF",
            }.get(act_id, full[:4].upper())

        left_lbl = _short(cfg.left_action, lw)
        right_lbl = _short(cfg.right_action, rw)
        bottom_lbl = ACTION_LABEL_BY_ID.get(cfg.bottom_action, "Disabled")
        top_lbl = ACTION_LABEL_BY_ID.get(cfg.top_action, "Disabled")

        zones = [
            (ZONE_LEFT, ix1, iy1 + th, ix1 + lw, split_y - 3, "#241D18", TERRA, cfg.left_enabled,
             f"{left_lbl}" + ("\n(inv)" if cfg.invert_left else "")),
            (ZONE_RIGHT, ix2 - rw, iy1 + th, ix2, split_y - 3, "#162420", SAGE, cfg.right_enabled,
             f"{right_lbl}" + ("\n(inv)" if cfg.invert_right else "")),
            (ZONE_BOTTOM, ix1, split_y + 1, ix2, iy2, "#142227", CYAN, cfg.bottom_enabled,
             f"◀   {bottom_lbl}   ▶" if bh < 34 else f"◀   {bottom_lbl}   |   {bottom_lbl}   ▶" + ("  (inv)" if cfg.invert_bottom else "")),
        ]
        if cfg.top_enabled:
            zones.append(
                (ZONE_TOP, ix1, iy1, ix2, iy1 + th - 3, "#201D28", PLUM, True,
                 f"◀   {top_lbl}   ▶" + ("  (inv)" if cfg.invert_top else ""))
            )

        for zone_id, x1, y1, x2, y2, fill_idle, z_accent, is_on, label in zones:
            is_hot = zone_id == active_zone
            fill = z_accent if (is_hot and is_on) else (fill_idle if is_on else "#181E1C")
            outline = z_accent if is_on else "#2C3330"
            draw_rounded_rect(c, x1, y1, x2, y2, 7, fill=fill, outline=outline, width=1.5 if is_hot else 1)
            c.create_text(
                (x1 + x2) / 2.0, (y1 + y2) / 2.0,
                text=label,
                fill=ESPRESSO if (is_hot and is_on) else (INK_SOFT if is_on else DIM),
                font=("Segoe UI", 8, "bold"),
                justify="center",
            )

        # Quiet center cursor canvas marker
        c.create_text(
            (ix1 + lw + ix2 - rw) / 2.0, (iy1 + th + split_y) / 2.0,
            text="CURSOR",
            fill="#3B423D",
            font=("Segoe UI", 8, "bold"),
        )
        c.create_line(w / 2.0, split_y + 10, w / 2.0, iy2 - 8, fill="#2E4A54", dash=(3, 4))

        if dot_px is not None:
            fx, fy, _ = dot_px
            acc = cfg.accent_hex()
            c.create_oval(fx - 11, fy - 11, fx + 11, fy + 11, fill="", outline=acc, width=1)
            c.create_oval(fx - 6, fy - 6, fx + 6, fy + 6, fill=INK, outline=acc, width=2)

    def _draw_dial(self, force: bool = False) -> None:
        if not hasattr(self, "_dial_canvas"):
            return
        angle_q = round(self.engine.dial_angle, 1)
        kind = self.engine.last_dial_kind
        sig = (angle_q, kind, self.config.accent_color)
        if not force and sig == self._last_dial_sig:
            return
        self._last_dial_sig = sig

        d = self._dial_canvas
        d.delete("all")
        cx, cy, r_outer = 34, 34, 30
        color = {
            "brightness": TERRA,
            "volume": SAGE,
            "seek": CYAN,
        }.get(kind, self.config.accent_hex())

        d.create_oval(cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer, fill=PANEL, outline=HAIRLINE, width=1)
        for i in range(24):
            ang = math.radians(i * 15 - 90)
            major = (i % 6 == 0)
            r_in = r_outer - (5.5 if major else 3.5)
            d.create_line(
                cx + r_in * math.cos(ang), cy + r_in * math.sin(ang),
                cx + (r_outer - 1.5) * math.cos(ang), cy + (r_outer - 1.5) * math.sin(ang),
                fill=color if major else "#313834",
                width=1.5 if major else 1,
            )

        needle_rad = math.radians(angle_q - 90)
        nx = cx + (r_outer - 9) * math.cos(needle_rad)
        ny = cy + (r_outer - 9) * math.sin(needle_rad)
        d.create_line(cx, cy, nx, ny, fill=color, width=2, capstyle="round")
        d.create_oval(cx - 4, cy - 4, cx + 4, cy + 4, fill=color, outline=PANEL, width=1)
        d.create_oval(nx - 2.5, ny - 2.5, nx + 2.5, ny + 2.5, fill=INK, outline=color, width=1)

    def _poll_foreground_app(self) -> None:
        if self._closing:
            return
        exe = get_foreground_exe() or "unknown"
        excluded = exe.lower() in {e.lower() for e in self.config.excluded_apps}
        self._active_app_text.set(f"{exe}  (paused)" if excluded else exe)
        self.root.after(1500, self._poll_foreground_app)

    def _poll_queue(self) -> None:
        if self._closing:
            return
        redraw = False
        latest_hud = None
        while True:
            try:
                item = self._ui_queue.get_nowait()
            except queue.Empty:
                break
            kind = item[0]
            if kind == "touch":
                _, x, y, tip_down, action = item
                self._last_dot_xy = (x, y, tip_down)
                redraw = True
                if self._wizard is not None:
                    self._wizard.feed_touch(x, y, tip_down)
                if action:
                    self._last_action_text.set(action.replace(":", " · ").title())
            elif kind == "hud":
                latest_hud = item
            elif kind == "status":
                self._status_text.set(item[1])
            elif kind == "enabled_sync":
                self._sync_toggle_button()
            elif kind == "show":
                self.root.deiconify()
                self.root.lift()
                self.root.focus_force()
            elif kind == "exit":
                self._quit_app()
                return

        if latest_hud and self.config.show_hud:
            _, h_kind, text, pct = latest_hud
            show_it = (
                (h_kind == "BRIGHTNESS" and self.config.show_brightness_bar)
                or (h_kind == "VOLUME" and self.config.show_hud_for_volume)
                or (h_kind == "SEEK" and self.config.show_hud_for_seek)
                or h_kind not in ("BRIGHTNESS", "VOLUME", "SEEK")
            )
            if show_it:
                self.hud.show(h_kind, text, pct)

        if redraw and self.root.state() != "withdrawn":
            self._draw_pad()
            self._draw_dial()

        self.root.after(20, self._poll_queue)

    def _apply_dark_titlebar(self) -> None:
        try:
            self.root.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
            dark = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), ctypes.sizeof(dark))
            rnd = ctypes.c_int(2)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(rnd), ctypes.sizeof(rnd))
        except Exception:
            pass

    def _open_calibration_wizard(self) -> None:
        if self._wizard is not None:
            return

        def _done(left_pct: float, right_pct: float, bottom_pct: float) -> None:
            self.config.left_width_pct = left_pct
            self.config.right_width_pct = right_pct
            self.config.bottom_height_pct = bottom_pct
            self.config.save()
            self._reload_vars_from_config()
            self._last_action_text.set(f"L {left_pct:.0f}% · R {right_pct:.0f}% · B {bottom_pct:.0f}%")

        self._wizard = CalibrationWizard(
            self.root,
            on_complete=_done,
            on_close=lambda: setattr(self, "_wizard", None),
        )

    def _minimize_to_tray(self) -> None:
        self.root.withdraw()

    def _quit_app(self) -> None:
        self._closing = True
        if self._save_after_id:
            self._flush_save()
        self.hud.cancel()
        self.listener.stop()
        self.mouse_blocker.stop()
        self.tray.stop()
        self.actions.close()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()
