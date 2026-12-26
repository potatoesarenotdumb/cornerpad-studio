import json
import os
import sys
from dataclasses import asdict, dataclass, field


def get_app_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


CONFIG_PATH = os.path.join(get_app_dir(), "config.json")

ACTION_BRIGHTNESS = "brightness"
ACTION_VOLUME = "volume"
ACTION_SEEK = "seek"
ACTION_SCROLL = "scroll"
ACTION_TABS = "tabs"
ACTION_MEDIA_PLAY = "media_play"
ACTION_MUTE = "mute"
ACTION_MEDIA_TRACK = "media_track"
ACTION_ALT_TAB = "alt_tab"
ACTION_TASK_VIEW = "task_view"
ACTION_NONE = "none"

ALL_ACTIONS = [
    (ACTION_BRIGHTNESS, "Brightness"),
    (ACTION_VOLUME, "Volume"),
    (ACTION_SEEK, "Video Seek"),
    (ACTION_SCROLL, "Scroll"),
    (ACTION_TABS, "Switch Tabs"),
    (ACTION_MEDIA_PLAY, "Play / Pause"),
    (ACTION_MUTE, "Mute Toggle"),
    (ACTION_MEDIA_TRACK, "Prev / Next Track"),
    (ACTION_ALT_TAB, "Alt + Tab"),
    (ACTION_TASK_VIEW, "Task View (Win+Tab)"),
    (ACTION_NONE, "Disabled"),
]

HUD_POSITIONS = ["top_center", "bottom_center", "top_right", "top_left"]

ACCENT_THEMES = {
    "terracotta": "#C47A4A",
    "copper": "#E0925C",
    "cyan": "#6FC3D8",
    "sage": "#6EC48C",
    "cream": "#F4E8D6",
}


@dataclass
class CornerPadConfig:
    # Master toggle
    enabled: bool = True

    # Independent edge zone sizes (%)
    left_width_pct: float = 16.0
    right_width_pct: float = 16.0
    bottom_height_pct: float = 24.0
    top_height_pct: float = 15.0

    # Customizable action per edge
    left_action: str = ACTION_BRIGHTNESS
    right_action: str = ACTION_VOLUME
    bottom_action: str = ACTION_SEEK
    top_action: str = ACTION_MEDIA_PLAY

    # Per-edge enable & invert toggles
    left_enabled: bool = True
    right_enabled: bool = True
    bottom_enabled: bool = True
    top_enabled: bool = False
    invert_left: bool = False
    invert_right: bool = False
    invert_bottom: bool = False
    invert_top: bool = False

    # Step sizes & sensitivity (tuned for snappy, instant response)
    brightness_step: int = 8
    volume_steps_per_tick: int = 2
    scroll_amount: int = 160          # Win32 WHEEL_DELTA units
    slide_sensitivity: float = 0.035  # Vertical fraction of pad per tick (lower = faster)
    seek_sensitivity: float = 0.035   # Horizontal fraction of pad per tick (lower = faster)
    enable_acceleration: bool = True
    max_accel_multiplier: float = 2.0

    # Video seek keys
    seek_mode: str = "arrows"         # "arrows" | "jl" | "shift_arrows" | "custom"
    custom_seek_back: str = "j"
    custom_seek_fwd: str = "l"

    # Tap settings
    enable_tap_in_zones: bool = True
    tap_min_ms: int = 25
    tap_max_ms: int = 360

    # Multi-finger & cursor suppression
    ignore_multifinger: bool = True
    block_touchpad_in_edges: bool = True
    pause_on_fullscreen: bool = False

    # Tactile rotary dial click sound
    enable_dial_sound: bool = True
    dial_sound_volume: float = 0.65
    dial_sound_style: str = "felt"  # "felt" | "bamboo" | "brass" | "windows"

    # Floating HUD customization
    show_hud: bool = True
    show_brightness_bar: bool = False             # Optional CornerPad HUD for brightness
    show_hud_for_volume: bool = False             # False = use real default Windows volume flyout
    show_hud_for_seek: bool = False               # False = seek silently with no floating flyout
    hud_position: str = "top_center"
    hud_alpha: float = 0.92
    hud_duration_ms: int = 1050

    # App behavior & appearance
    start_minimized: bool = False
    accent_color: str = "terracotta"

    # Auto-pause when any of these executables is focused (gaming / fullscreen apps)
    excluded_apps: list[str] = field(default_factory=list)

    # External monitor DDC/CI brightness mirror
    sync_external_monitors: bool = False

    # Per-app profiles: list of dicts with keys:
    # exe, bottom_action, left_action, right_action, top_action, seek_mode
    app_profiles: list[dict] = field(default_factory=list)

    def save(self, path: str = CONFIG_PATH) -> None:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2)

    def export_to(self, path: str) -> None:
        self.save(path)

    @classmethod
    def load(cls, path: str = CONFIG_PATH) -> "CornerPadConfig":
        if not os.path.exists(path):
            cfg = cls()
            cfg.save(path)
            return cfg
        try:
            with open(path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            # Backwards-compat for older side_width_pct key
            if "side_width_pct" in raw:
                raw.setdefault("left_width_pct", raw["side_width_pct"])
                raw.setdefault("right_width_pct", raw["side_width_pct"])
            valid = {k: v for k, v in raw.items() if k in cls.__dataclass_fields__}
            return cls(**valid)
        except Exception:
            return cls()

    @classmethod
    def reset_defaults(cls, path: str = CONFIG_PATH) -> "CornerPadConfig":
        cfg = cls()
        cfg.save(path)
        return cfg

    def accent_hex(self) -> str:
        return ACCENT_THEMES.get(self.accent_color, "#C47A4A")


RECOMMENDED_APP_PROFILES = [
    {
        "exe": "chrome.exe",
        "left_action": ACTION_BRIGHTNESS,
        "right_action": ACTION_VOLUME,
        "bottom_action": ACTION_SEEK,
        "top_action": ACTION_MEDIA_PLAY,
        "seek_mode": "jl",
    },
    {
        "exe": "vlc.exe",
        "left_action": ACTION_BRIGHTNESS,
        "right_action": ACTION_VOLUME,
        "bottom_action": ACTION_SEEK,
        "top_action": ACTION_MEDIA_PLAY,
        "seek_mode": "arrows",
    },
    {
        "exe": "code.exe",
        "left_action": ACTION_BRIGHTNESS,
        "right_action": ACTION_VOLUME,
        "bottom_action": ACTION_TABS,
        "top_action": ACTION_ALT_TAB,
        "seek_mode": "arrows",
    },
    {
        "exe": "spotify.exe",
        "left_action": ACTION_BRIGHTNESS,
        "right_action": ACTION_VOLUME,
        "bottom_action": ACTION_MEDIA_TRACK,
        "top_action": ACTION_MEDIA_PLAY,
        "seek_mode": "arrows",
    },
]
