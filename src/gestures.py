from dataclasses import dataclass
from typing import Callable, Optional
from .actions import SystemActions, get_foreground_exe, is_foreground_fullscreen
from .config import (
    ACTION_ALT_TAB,
    ACTION_BRIGHTNESS,
    ACTION_MEDIA_PLAY,
    ACTION_MEDIA_TRACK,
    ACTION_MUTE,
    ACTION_NONE,
    ACTION_SCROLL,
    ACTION_SEEK,
    ACTION_TABS,
    ACTION_TASK_VIEW,
    ACTION_VOLUME,
    CornerPadConfig,
)
from .touchpad import TouchSample

ZONE_NONE = "none"
ZONE_LEFT = "left"
ZONE_RIGHT = "right"
ZONE_BOTTOM = "bottom"
ZONE_TOP = "top"
ZONE_CORNER_BL = "corner_bl"
ZONE_CORNER_BR = "corner_br"

STALE_CONTACT_SECONDS = 0.55
CONTEXT_CACHE_SECONDS = 0.25


def _edge_bounds(
    left_width_pct: float,
    right_width_pct: float,
    bottom_height_pct: float,
    top_height_pct: float = 15.0,
) -> tuple[float, float, float, float]:
    lw = max(0.05, min(0.42, left_width_pct / 100.0))
    rw = max(0.05, min(0.42, right_width_pct / 100.0))
    bh = max(0.08, min(0.48, bottom_height_pct / 100.0))
    th = max(0.06, min(0.30, top_height_pct / 100.0))
    return lw, rw, bh, th


def detect_zone(
    x: float,
    y: float,
    left_width_pct: float,
    right_width_pct: float,
    bottom_height_pct: float,
    top_enabled: bool = False,
    top_height_pct: float = 15.0,
) -> str:
    lw, rw, bh, th = _edge_bounds(left_width_pct, right_width_pct, bottom_height_pct, top_height_pct)
    if y >= 1.0 - bh:
        return ZONE_BOTTOM
    if top_enabled and y <= th:
        return ZONE_TOP
    if x <= lw:
        return ZONE_LEFT
    if x >= 1.0 - rw:
        return ZONE_RIGHT
    return ZONE_NONE


def _is_inside_zone(
    zone: str,
    x: float,
    y: float,
    left_width_pct: float,
    right_width_pct: float,
    bottom_height_pct: float,
    top_enabled: bool,
    top_height_pct: float,
) -> bool:
    lw, rw, bh, th = _edge_bounds(left_width_pct, right_width_pct, bottom_height_pct, top_height_pct)
    if zone == ZONE_BOTTOM:
        return y >= 1.0 - bh
    if zone == ZONE_TOP:
        return top_enabled and y <= th
    if zone == ZONE_LEFT:
        return x <= lw and not (top_enabled and y <= th)
    if zone == ZONE_RIGHT:
        return x >= 1.0 - rw and not (top_enabled and y <= th)
    if zone == ZONE_CORNER_BL:
        return x <= lw and y >= 1.0 - bh
    if zone == ZONE_CORNER_BR:
        return x >= 1.0 - rw and y >= 1.0 - bh
    return False


@dataclass
class _ContactState:
    zone: str
    start_x: float
    start_y: float
    anchor_x: float
    anchor_y: float
    start_time: float
    last_time: float
    dragged: bool = False
    cancelled: bool = False


class CornerGestureEngine:
    """
    Edge & corner gesture recognizer with:
    - Hardware palm rejection (ignores Confidence == 0 contacts)
    - Smart bottom-left / bottom-right corner disambiguation (slide up = side edge, slide sideways = bottom edge)
    - Strict boundary cancellation: dragging into the center immediately cancels & releases cursor freeze
    - Stale-contact auto-expiry so dropped lift events never freeze the mouse
    - Cached foreground app / fullscreen lookup for zero-overhead 120–240 Hz input handling
    """

    def __init__(
        self,
        config: CornerPadConfig,
        actions: SystemActions,
        foreground_exe_fn: Callable[[], Optional[str]] = get_foreground_exe,
        fullscreen_fn: Callable[[], bool] = is_foreground_fullscreen,
    ) -> None:
        self.config = config
        self.actions = actions
        self._foreground_exe_fn = foreground_exe_fn
        self._fullscreen_fn = fullscreen_fn
        self._active: dict[int, _ContactState] = {}
        self.dial_angle: float = 0.0
        self.last_dial_kind: str = "brightness"
        self._ctx_time: float = -10.0
        self._cached_exe: Optional[str] = None
        self._cached_fullscreen: bool = False

    def _prune_stale(self, now: float) -> None:
        stale = [cid for cid, st in self._active.items() if (now - st.last_time) > STALE_CONTACT_SECONDS]
        for cid in stale:
            self._active.pop(cid, None)

    def _refresh_context(self, now: float, force: bool = False) -> tuple[Optional[str], bool]:
        if force or (now - self._ctx_time) >= CONTEXT_CACHE_SECONDS:
            self._cached_exe = self._foreground_exe_fn()
            self._cached_fullscreen = self._fullscreen_fn() if self.config.pause_on_fullscreen else False
            self._ctx_time = now
        return self._cached_exe, self._cached_fullscreen

    def is_suppressing(self) -> bool:
        if not self.config.enabled or not self.config.block_touchpad_in_edges:
            return False
        return any(not st.cancelled for st in self._active.values())

    def active_zone(self) -> Optional[str]:
        if not self.config.enabled:
            return None
        for st in self._active.values():
            if not st.cancelled and st.zone in (ZONE_LEFT, ZONE_RIGHT, ZONE_BOTTOM, ZONE_TOP):
                return st.zone
        return None

    def _is_paused_by_context(self, now: float) -> bool:
        exe, is_fs = self._refresh_context(now, force=True)
        if self.config.excluded_apps and exe:
            if exe.lower() in {e.lower() for e in self.config.excluded_apps}:
                return True
        if self.config.pause_on_fullscreen and is_fs:
            return True
        return False

    def _active_profile(self, now: float) -> Optional[dict]:
        if not self.config.app_profiles:
            return None
        exe, _ = self._refresh_context(now, force=False)
        if not exe:
            return None
        low = exe.lower()
        for prof in self.config.app_profiles:
            if str(prof.get("exe", "")).lower() == low:
                return prof
        return None

    def _zone_spec(self, zone: str, profile: Optional[dict] = None) -> tuple[bool, str, bool, bool]:
        if zone == ZONE_LEFT:
            act = str(profile.get("left_action", self.config.left_action)) if profile else self.config.left_action
            return (self.config.left_enabled, act, self.config.invert_left, False)
        if zone == ZONE_RIGHT:
            act = str(profile.get("right_action", self.config.right_action)) if profile else self.config.right_action
            return (self.config.right_enabled, act, self.config.invert_right, False)
        if zone == ZONE_BOTTOM:
            act = str(profile.get("bottom_action", self.config.bottom_action)) if profile else self.config.bottom_action
            return (self.config.bottom_enabled, act, self.config.invert_bottom, True)
        if zone == ZONE_TOP:
            act = str(profile.get("top_action", self.config.top_action)) if profile else self.config.top_action
            return (self.config.top_enabled, act, self.config.invert_top, True)
        return (False, ACTION_NONE, False, False)

    def _accel_multiplier(self, distance: float, dt: float) -> float:
        if not self.config.enable_acceleration or dt <= 0.001:
            return 1.0
        speed = abs(distance) / dt  # normalized pad units / sec
        if speed <= 0.85:
            return 1.0
        extra = (speed - 0.85) * 0.75
        return max(1.0, min(self.config.max_accel_multiplier, 1.0 + extra))

    def _dispatch(
        self,
        action: str,
        direction: int,
        horizontal: bool,
        ticks: int = 1,
        profile: Optional[dict] = None,
    ) -> str:
        clamped_ticks = max(1, min(ticks, 8))
        self.dial_angle = (self.dial_angle + direction * clamped_ticks * 12.0) % 360.0
        self.last_dial_kind = action
        seek_mode = str(profile.get("seek_mode", self.config.seek_mode)) if profile else self.config.seek_mode
        if action == ACTION_BRIGHTNESS:
            self.actions.change_brightness(direction, self.config.brightness_step * clamped_ticks)
            return f"brightness:{'+' if direction > 0 else '-'}"
        if action == ACTION_VOLUME:
            self.actions.change_volume(direction, self.config.volume_steps_per_tick * clamped_ticks)
            return f"volume:{'+' if direction > 0 else '-'}"
        if action == ACTION_SEEK:
            for i in range(clamped_ticks):
                self.actions.seek(
                    direction,
                    seek_mode,
                    self.config.custom_seek_back,
                    self.config.custom_seek_fwd,
                )
                if i < clamped_ticks - 1:
                    self.dial_angle = (self.dial_angle + direction * 6.0) % 360.0
            return f"seek:{'forward' if direction > 0 else 'back'}"
        if action == ACTION_SCROLL:
            for _ in range(clamped_ticks):
                self.actions.scroll(direction, self.config.scroll_amount, horizontal=horizontal)
            return f"scroll:{'+' if direction > 0 else '-'}"
        if action == ACTION_TABS:
            self.actions.switch_tab(direction)
            return f"tab:{'next' if direction > 0 else 'prev'}"
        if action == ACTION_MEDIA_PLAY:
            self.actions.media_play_pause()
            return "media:play_pause"
        if action == ACTION_MUTE:
            self.actions.mute_toggle()
            return "volume:mute"
        if action == ACTION_MEDIA_TRACK:
            self.actions.media_track(direction)
            return f"media:{'next' if direction > 0 else 'prev'}"
        if action == ACTION_ALT_TAB:
            self.actions.alt_tab(direction)
            return f"alt_tab:{'next' if direction > 0 else 'prev'}"
        if action == ACTION_TASK_VIEW:
            self.actions.task_view()
            return "win:task_view"
        return ""

    def _classify_touchdown(self, x: float, y: float, profile: Optional[dict]) -> tuple[str, bool]:
        lw, rw, bh, _ = _edge_bounds(
            self.config.left_width_pct,
            self.config.right_width_pct,
            self.config.bottom_height_pct,
            self.config.top_height_pct,
        )
        # Disambiguate overlapping bottom-left / bottom-right corners when both edges are active
        if y >= 1.0 - bh and x <= lw:
            l_on, l_act, _, _ = self._zone_spec(ZONE_LEFT, profile)
            b_on, b_act, _, _ = self._zone_spec(ZONE_BOTTOM, profile)
            if l_on and l_act != ACTION_NONE and b_on and b_act != ACTION_NONE:
                return ZONE_CORNER_BL, False
        if y >= 1.0 - bh and x >= 1.0 - rw:
            r_on, r_act, _, _ = self._zone_spec(ZONE_RIGHT, profile)
            b_on, b_act, _, _ = self._zone_spec(ZONE_BOTTOM, profile)
            if r_on and r_act != ACTION_NONE and b_on and b_act != ACTION_NONE:
                return ZONE_CORNER_BR, False

        zone = detect_zone(
            x, y,
            self.config.left_width_pct,
            self.config.right_width_pct,
            self.config.bottom_height_pct,
            self.config.top_enabled,
            self.config.top_height_pct,
        )
        enabled, action, _, _ = self._zone_spec(zone, profile)
        return zone, (not enabled or action == ACTION_NONE)

    def process(self, sample: TouchSample) -> Optional[str]:
        if not self.config.enabled:
            self._active.clear()
            return None

        self._prune_stale(sample.timestamp)

        if self.config.ignore_multifinger and sample.contact_count > 1:
            self._active.clear()
            return None

        cid = sample.contact_id

        if not sample.tip_down:
            state = self._active.pop(cid, None)
            if state and not state.cancelled and not state.dragged:
                return self._handle_tap(state, sample.timestamp)
            return None

        # Hardware palm rejection: ignore low-confidence contacts completely
        if not sample.confidence:
            existing = self._active.get(cid)
            if existing is not None:
                existing.cancelled = True
            return None

        state = self._active.get(cid)
        if state is None:
            if self._is_paused_by_context(sample.timestamp):
                self._active[cid] = _ContactState(
                    ZONE_NONE, sample.x, sample.y, sample.x, sample.y,
                    sample.timestamp, sample.timestamp, cancelled=True,
                )
                return None

            profile = self._active_profile(sample.timestamp)
            zone, cancelled = self._classify_touchdown(sample.x, sample.y, profile)
            self._active[cid] = _ContactState(
                zone=zone,
                start_x=sample.x,
                start_y=sample.y,
                anchor_x=sample.x,
                anchor_y=sample.y,
                start_time=sample.timestamp,
                last_time=sample.timestamp,
                cancelled=cancelled,
            )
            return None

        if state.cancelled:
            state.last_time = sample.timestamp
            return None

        # Immediately cancel & release cursor freeze if finger exits its active edge zone
        if not _is_inside_zone(
            state.zone, sample.x, sample.y,
            self.config.left_width_pct,
            self.config.right_width_pct,
            self.config.bottom_height_pct,
            self.config.top_enabled,
            self.config.top_height_pct,
        ):
            # While still resolving a corner overlap, allow sliding UP into the side edge or RIGHT/LEFT along bottom!
            if state.zone in (ZONE_CORNER_BL, ZONE_CORNER_BR):
                side_zone = ZONE_LEFT if state.zone == ZONE_CORNER_BL else ZONE_RIGHT
                in_side = _is_inside_zone(
                    side_zone, sample.x, sample.y,
                    self.config.left_width_pct, self.config.right_width_pct,
                    self.config.bottom_height_pct, self.config.top_enabled, self.config.top_height_pct,
                )
                in_bot = _is_inside_zone(
                    ZONE_BOTTOM, sample.x, sample.y,
                    self.config.left_width_pct, self.config.right_width_pct,
                    self.config.bottom_height_pct, self.config.top_enabled, self.config.top_height_pct,
                )
                if in_side:
                    state.zone = side_zone
                elif in_bot:
                    state.zone = ZONE_BOTTOM
                else:
                    state.cancelled = True
                    state.last_time = sample.timestamp
                    return None
            else:
                state.cancelled = True
                state.last_time = sample.timestamp
                return None

        dt = max(0.004, sample.timestamp - state.last_time)
        state.last_time = sample.timestamp

        profile = self._active_profile(sample.timestamp)

        # Resolve ambiguous corner once finger clearly moves horizontally or vertically
        if state.zone in (ZONE_CORNER_BL, ZONE_CORNER_BR):
            adx = abs(sample.x - state.start_x)
            ady = abs(sample.y - state.start_y)
            if max(adx, ady) < 0.022:
                return None
            state.zone = (ZONE_LEFT if state.zone == ZONE_CORNER_BL else ZONE_RIGHT) if ady > adx else ZONE_BOTTOM

        _, action, invert, is_horizontal = self._zone_spec(state.zone, profile)
        if action in (ACTION_NONE, ACTION_MEDIA_PLAY, ACTION_MUTE, ACTION_TASK_VIEW):
            return None

        if is_horizontal:
            dx = sample.x - state.anchor_x
            h_step = max(0.015, self.config.seek_sensitivity)
            if not state.dragged and abs(sample.y - state.start_y) > 0.16 and abs(dx) < h_step:
                state.cancelled = True
                return None
            if abs(dx) >= h_step:
                raw_dir = 1 if dx > 0 else -1
                raw_ticks = int(abs(dx) / h_step)
                accel = self._accel_multiplier(dx, dt)
                step_count = max(1, min(3, int(round(raw_ticks * accel))))
                state.anchor_x += raw_dir * raw_ticks * h_step
                state.dragged = True
                direction = -raw_dir if invert else raw_dir
                return self._dispatch(action, direction, True, step_count, profile)
        else:
            dy = state.anchor_y - sample.y
            v_step = max(0.015, self.config.slide_sensitivity)
            if not state.dragged and abs(sample.x - state.start_x) > 0.14 and abs(dy) < v_step:
                state.cancelled = True
                return None
            if abs(dy) >= v_step:
                raw_dir = 1 if dy > 0 else -1
                raw_ticks = int(abs(dy) / v_step)
                accel = self._accel_multiplier(dy, dt)
                step_count = max(1, min(3, int(round(raw_ticks * accel))))
                state.anchor_y -= raw_dir * raw_ticks * v_step
                state.dragged = True
                direction = -raw_dir if invert else raw_dir
                return self._dispatch(action, direction, False, step_count, profile)

        return None

    def _handle_tap(self, state: _ContactState, end_time: float) -> Optional[str]:
        if not self.config.enable_tap_in_zones:
            return None
        dur_ms = (end_time - state.start_time) * 1000.0
        if dur_ms < self.config.tap_min_ms or dur_ms > self.config.tap_max_ms:
            return None

        zone = state.zone
        if zone in (ZONE_CORNER_BL, ZONE_CORNER_BR):
            zone = ZONE_BOTTOM

        profile = self._active_profile(end_time)
        enabled, action, invert, is_horizontal = self._zone_spec(zone, profile)
        if not enabled or action == ACTION_NONE:
            return None

        if is_horizontal:
            raw_dir = -1 if state.start_x < 0.5 else 1
        else:
            usable_h = max(0.2, 1.0 - (self.config.bottom_height_pct / 100.0))
            raw_dir = 1 if state.start_y <= (usable_h * 0.5) else -1

        direction = -raw_dir if invert else raw_dir
        res = self._dispatch(action, direction, is_horizontal, ticks=1, profile=profile)
        return f"{res} (tap)" if res else None
