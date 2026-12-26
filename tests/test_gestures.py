import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import (
    ACTION_MEDIA_PLAY,
    ACTION_MUTE,
    ACTION_SCROLL,
    ACTION_TABS,
    ACTION_VOLUME,
    CornerPadConfig,
)
from src.gestures import (
    ZONE_BOTTOM,
    ZONE_LEFT,
    ZONE_NONE,
    ZONE_RIGHT,
    ZONE_TOP,
    CornerGestureEngine,
    detect_zone,
)
from src.touchpad import TouchSample


class FakeActions:
    def __init__(self) -> None:
        self.events: list[tuple] = []

    def change_brightness(self, direction: int, step: int = 5) -> int:
        self.events.append(("brightness", direction, step))
        return 50 + direction * step

    def change_volume(self, direction: int, steps: int = 1) -> None:
        self.events.append(("volume", direction, steps))

    def seek(self, direction: int, mode: str = "arrows", custom_back: str = "j", custom_fwd: str = "l") -> None:
        self.events.append(("seek", direction, mode, custom_back, custom_fwd))

    def scroll(self, direction: int, amount: int = 120, horizontal: bool = False) -> None:
        self.events.append(("scroll", direction, amount, horizontal))

    def switch_tab(self, direction: int) -> None:
        self.events.append(("tabs", direction))

    def media_play_pause(self) -> None:
        self.events.append(("media_play",))

    def mute_toggle(self) -> None:
        self.events.append(("mute",))

    def media_track(self, direction: int) -> None:
        self.events.append(("media_track", direction))

    def alt_tab(self, direction: int) -> None:
        self.events.append(("alt_tab", direction))

    def task_view(self) -> None:
        self.events.append(("task_view",))


class TestCustomizableEdgeGestures(unittest.TestCase):
    def setUp(self) -> None:
        self.active_exe = "chrome.exe"
        self.is_fullscreen = False
        self.cfg = CornerPadConfig(left_width_pct=16.0, right_width_pct=18.0, bottom_height_pct=24.0)
        self.actions = FakeActions()
        self.engine = CornerGestureEngine(
            self.cfg,
            self.actions,  # type: ignore[arg-type]
            foreground_exe_fn=lambda: self.active_exe,
            fullscreen_fn=lambda: self.is_fullscreen,
        )

    def test_independent_zone_widths(self) -> None:
        self.assertEqual(detect_zone(0.15, 0.30, 16, 18, 24), ZONE_LEFT)
        self.assertEqual(detect_zone(0.17, 0.30, 16, 18, 24), ZONE_NONE)
        self.assertEqual(detect_zone(0.83, 0.30, 16, 18, 24), ZONE_RIGHT)
        self.assertEqual(detect_zone(0.81, 0.30, 16, 18, 24), ZONE_NONE)
        self.assertEqual(detect_zone(0.50, 0.80, 16, 18, 24), ZONE_BOTTOM)

    def test_drag_from_center_ignored(self) -> None:
        self.engine.process(TouchSample(0, 0.50, 0.40, True, 1, 1.00))
        self.engine.process(TouchSample(0, 0.05, 0.20, True, 1, 1.10))
        self.engine.process(TouchSample(0, 0.05, 0.20, False, 1, 1.15))
        self.assertEqual(self.actions.events, [])

    def test_custom_action_remapping_and_invert(self) -> None:
        self.cfg.left_action = ACTION_VOLUME
        self.cfg.invert_left = True
        self.cfg.bottom_action = ACTION_TABS
        self.cfg.right_action = ACTION_SCROLL

        # Left edge moved UP with invert -> volume DOWN
        self.engine.process(TouchSample(0, 0.05, 0.50, True, 1, 1.00))
        self.engine.process(TouchSample(0, 0.05, 0.30, True, 1, 1.10))
        self.engine.process(TouchSample(0, 0.05, 0.30, False, 1, 1.15))
        self.assertTrue(any(e[0] == "volume" and e[1] == -1 for e in self.actions.events))

        # Bottom tap right half -> next tab
        self.engine.process(TouchSample(0, 0.75, 0.90, True, 1, 2.00))
        self.engine.process(TouchSample(0, 0.75, 0.90, False, 1, 2.10))
        self.assertTrue(any(e[0] == "tabs" and e[1] == 1 for e in self.actions.events))

        # Right edge moved UP -> scroll up
        self.engine.process(TouchSample(0, 0.95, 0.50, True, 1, 3.00))
        self.engine.process(TouchSample(0, 0.95, 0.30, True, 1, 3.10))
        self.engine.process(TouchSample(0, 0.95, 0.30, False, 1, 3.15))
        self.assertTrue(any(e[0] == "scroll" and e[1] == 1 for e in self.actions.events))

    def test_excluded_game_auto_pauses(self) -> None:
        self.cfg.excluded_apps = ["valorant.exe"]
        self.active_exe = "VALORANT.exe"
        self.engine.process(TouchSample(0, 0.05, 0.50, True, 1, 1.00))
        self.engine.process(TouchSample(0, 0.05, 0.25, True, 1, 1.10))
        self.engine.process(TouchSample(0, 0.05, 0.25, False, 1, 1.15))
        self.assertEqual(self.actions.events, [])

    def test_multifinger_scroll_cancels(self) -> None:
        self.engine.process(TouchSample(0, 0.05, 0.50, True, 1, 1.00))
        self.engine.process(TouchSample(0, 0.05, 0.30, True, 2, 1.05))
        self.engine.process(TouchSample(0, 0.05, 0.30, False, 1, 1.10))
        self.assertEqual(self.actions.events, [])

    def test_config_export_import_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "profile.json")
            self.cfg.accent_color = "violet"
            self.cfg.hud_position = "bottom_center"
            self.cfg.excluded_apps = ["cs2.exe"]
            self.cfg.export_to(p)
            loaded = CornerPadConfig.load(p)
            self.assertEqual(loaded.accent_color, "violet")
            self.assertEqual(loaded.hud_position, "bottom_center")
            self.assertEqual(loaded.excluded_apps, ["cs2.exe"])

    def test_mouse_suppression_state(self) -> None:
        # Center area must NOT suppress mouse
        self.engine.process(TouchSample(0, 0.50, 0.40, True, 1, 1.00))
        self.assertFalse(self.engine.is_suppressing())
        self.engine.process(TouchSample(0, 0.50, 0.40, False, 1, 1.10))

        # Left edge MUST suppress mouse while finger is down
        self.engine.process(TouchSample(0, 0.05, 0.40, True, 1, 2.00))
        self.assertTrue(self.engine.is_suppressing())
        self.engine.process(TouchSample(0, 0.05, 0.25, True, 1, 2.10))
        self.assertTrue(self.engine.is_suppressing())

        # Multi-finger immediately releases suppression
        self.engine.process(TouchSample(0, 0.05, 0.25, True, 2, 2.12))
        self.assertFalse(self.engine.is_suppressing())

        # Edge touch lifts -> suppression clears
        self.engine.process(TouchSample(1, 0.95, 0.40, True, 1, 3.00))
        self.assertTrue(self.engine.is_suppressing())
        self.engine.process(TouchSample(1, 0.95, 0.40, False, 1, 3.05))
        self.assertFalse(self.engine.is_suppressing())

        # Disabled toggle never suppresses
        self.cfg.block_touchpad_in_edges = False
        self.engine.process(TouchSample(2, 0.05, 0.40, True, 1, 4.00))
        self.assertFalse(self.engine.is_suppressing())

    def test_single_instance_mutex(self) -> None:
        from src.single_instance import SingleInstanceGuard

        name = f"Local\\CornerPadTestMutex_{os.getpid()}"
        g1 = SingleInstanceGuard(name)
        g2 = SingleInstanceGuard(name)
        try:
            self.assertTrue(g1.acquire())
            self.assertFalse(g2.acquire())
        finally:
            g1.release()
            g2.release()
        g3 = SingleInstanceGuard(name)
        self.assertTrue(g3.acquire())
        g3.release()

    def test_top_edge_and_media_actions(self) -> None:
        self.cfg.top_enabled = True
        self.cfg.top_height_pct = 16.0
        self.cfg.top_action = ACTION_MEDIA_PLAY
        self.assertEqual(detect_zone(0.50, 0.08, 16, 18, 24, True, 16), ZONE_TOP)
        self.engine.process(TouchSample(0, 0.50, 0.08, True, 1, 1.00))
        self.engine.process(TouchSample(0, 0.50, 0.08, False, 1, 1.10))
        self.assertIn(("media_play",), self.actions.events)

        self.cfg.top_action = ACTION_MUTE
        self.engine.process(TouchSample(1, 0.50, 0.08, True, 1, 2.00))
        self.engine.process(TouchSample(1, 0.50, 0.08, False, 1, 2.10))
        self.assertIn(("mute",), self.actions.events)

    def test_fullscreen_auto_pause(self) -> None:
        self.cfg.pause_on_fullscreen = True
        self.is_fullscreen = True
        self.engine.process(TouchSample(0, 0.05, 0.40, True, 1, 1.00))
        self.engine.process(TouchSample(0, 0.05, 0.20, True, 1, 1.05))
        self.engine.process(TouchSample(0, 0.05, 0.20, False, 1, 1.10))
        self.assertEqual(self.actions.events, [])

    def test_velocity_acceleration_scales_fast_flicks(self) -> None:
        self.cfg.enable_acceleration = True
        self.cfg.slide_sensitivity = 0.04
        # Slow slide: 0.08 over 0.5s (speed=0.16) -> 2 ticks * 1.0 = step 16
        self.engine.process(TouchSample(0, 0.05, 0.50, True, 1, 1.00))
        self.engine.process(TouchSample(0, 0.05, 0.42, True, 1, 1.50))
        self.engine.process(TouchSample(0, 0.05, 0.42, False, 1, 1.60))
        slow_step = self.actions.events[0][2]

        self.actions.events.clear()
        # Fast flick: 0.08 over 0.04s (speed=2.0) -> accelerated larger step!
        self.engine.process(TouchSample(1, 0.05, 0.50, True, 1, 2.00))
        self.engine.process(TouchSample(1, 0.05, 0.42, True, 1, 2.04))
        self.engine.process(TouchSample(1, 0.05, 0.42, False, 1, 2.10))
        fast_step = self.actions.events[0][2]
        self.assertGreater(fast_step, slow_step)

    def test_palm_rejection_and_corner_disambiguation_and_stale_expiry(self) -> None:
        # 1. Palm touch (confidence=False) must NOT trigger actions or freeze cursor
        self.engine.process(TouchSample(0, 0.05, 0.90, True, 1, 1.00, confidence=False))
        self.engine.process(TouchSample(0, 0.30, 0.90, True, 1, 1.10, confidence=False))
        self.assertFalse(self.engine.is_suppressing())
        self.assertIsNone(self.engine.active_zone())
        self.assertEqual(self.actions.events, [])
        self.engine.process(TouchSample(0, 0.30, 0.90, False, 1, 1.15, confidence=False))

        # 2. Bottom-left corner: slide UP -> LEFT edge (brightness)!
        self.engine.process(TouchSample(1, 0.04, 0.92, True, 1, 2.00))
        self.engine.process(TouchSample(1, 0.04, 0.85, True, 1, 2.08))
        self.engine.process(TouchSample(1, 0.04, 0.70, True, 1, 2.16))
        self.assertEqual(self.engine.active_zone(), ZONE_LEFT)
        self.assertTrue(any(e[0] == "brightness" and e[1] == 1 for e in self.actions.events))
        self.engine.process(TouchSample(1, 0.04, 0.70, False, 1, 2.20))

        # 3. Bottom-left corner: slide RIGHT -> BOTTOM edge (seek)!
        self.actions.events.clear()
        self.engine.process(TouchSample(2, 0.04, 0.92, True, 1, 3.00))
        self.engine.process(TouchSample(2, 0.14, 0.92, True, 1, 3.10))
        self.assertEqual(self.engine.active_zone(), ZONE_BOTTOM)
        self.assertTrue(any(e[0] == "seek" and e[1] == 1 for e in self.actions.events))
        self.engine.process(TouchSample(2, 0.14, 0.92, False, 1, 3.15))

        # 4. Dropped lift packet expires cleanly after STALE_CONTACT_SECONDS
        self.engine.process(TouchSample(3, 0.05, 0.40, True, 1, 4.00))
        self.assertTrue(self.engine.is_suppressing())
        # Next sample 1.0s later in CENTER with a new finger -> old contact pruned, cursor free!
        self.engine.process(TouchSample(4, 0.50, 0.50, True, 1, 5.00))
        self.assertFalse(self.engine.is_suppressing())
        self.assertIsNone(self.engine.active_zone())

    def test_per_app_profiles_override_actions_and_seek_mode(self) -> None:
        from src.config import RECOMMENDED_APP_PROFILES

        self.cfg.app_profiles = [dict(p) for p in RECOMMENDED_APP_PROFILES]

        # Chrome -> bottom seek uses J/L
        self.active_exe = "chrome.exe"
        self.engine.process(TouchSample(0, 0.75, 0.90, True, 1, 1.00))
        self.engine.process(TouchSample(0, 0.75, 0.90, False, 1, 1.10))
        self.assertEqual(self.actions.events[-1][0], "seek")
        self.assertEqual(self.actions.events[-1][2], "jl")

        # VS Code -> bottom switches tabs
        self.active_exe = "code.exe"
        self.engine.process(TouchSample(1, 0.75, 0.90, True, 1, 2.00))
        self.engine.process(TouchSample(1, 0.75, 0.90, False, 1, 2.10))
        self.assertEqual(self.actions.events[-1], ("tabs", 1))

        # Spotify -> bottom skips track
        self.active_exe = "spotify.exe"
        self.engine.process(TouchSample(2, 0.75, 0.90, True, 1, 3.00))
        self.engine.process(TouchSample(2, 0.75, 0.90, False, 1, 3.10))
        self.assertEqual(self.actions.events[-1], ("media_track", 1))

        # Unknown app -> global defaults (arrows)
        self.active_exe = "notepad.exe"
        self.engine.process(TouchSample(3, 0.75, 0.90, True, 1, 4.00))
        self.engine.process(TouchSample(3, 0.75, 0.90, False, 1, 4.10))
        self.assertEqual(self.actions.events[-1][0], "seek")
        self.assertEqual(self.actions.events[-1][2], "arrows")

    def test_ddc_monitor_enumeration_safe(self) -> None:
        from src.ddc_brightness import get_external_monitor_count

        count = get_external_monitor_count()
        self.assertIsInstance(count, int)
        self.assertGreaterEqual(count, 0)

    def test_icon_generation_and_calibration_math(self) -> None:
        from src.calibration import compute_calibrated_pct
        from src.icon_gen import ensure_icon_file

        with tempfile.TemporaryDirectory() as td:
            ico_path = os.path.join(td, "test.ico")
            out = ensure_icon_file(ico_path)
            self.assertTrue(os.path.exists(out))
            with open(out, "rb") as f:
                data = f.read()
            self.assertGreater(len(data), 500)
            self.assertEqual(data[:6], b"\x00\x00\x01\x00\x04\x00")  # valid 4-size ICO header

        self.assertAlmostEqual(compute_calibrated_pct([0.05, 0.12, 0.14], "left"), 17.0)
        self.assertAlmostEqual(compute_calibrated_pct([0.95, 0.88, 0.85], "right"), 18.0)
        self.assertAlmostEqual(compute_calibrated_pct([0.92, 0.80, 0.78], "bottom"), 25.0)

    def test_dial_sound_wav_synthesis_and_throttle(self) -> None:
        from src.dial_sound import DialSoundPlayer, synthesize_dial_tick_wav

        for style in ("felt", "bamboo", "brass"):
            wav = synthesize_dial_tick_wav(style=style, pitch_scale=1.0, volume=0.65)
            self.assertEqual(wav[:4], b"RIFF")
            self.assertEqual(wav[8:12], b"WAVE")
            self.assertGreater(len(wav), 400)

        player = DialSoundPlayer(enabled=False, volume=0.65, style="felt")
        self.assertFalse(player.play("volume", 1))  # disabled -> silent

        # Verify stale WAVs from other styles are removed automatically on switch
        stale_path = os.path.join(player._tick_dir, "v3_bamboo_volume_up.wav")
        with open(stale_path, "wb") as f:
            f.write(b"stale")
        player.configure(enabled=False, volume=0.65, style="brass")
        self.assertFalse(os.path.exists(stale_path))
        player.configure(enabled=False, volume=0.65, style="felt")

    def test_dragging_out_of_edge_to_center_cancels_immediately(self) -> None:
        # Bottom edge (24% -> y >= 0.76): start seek, drag along edge -> works,
        # then slowly drag up into center (y = 0.65) -> must stop & release cursor freeze.
        self.engine.process(TouchSample(0, 0.20, 0.90, True, 1, 1.00))
        self.assertTrue(self.engine.is_suppressing())
        self.engine.process(TouchSample(0, 0.30, 0.90, True, 1, 1.10))
        self.assertTrue(any(e[0] == "seek" for e in self.actions.events))

        self.actions.events.clear()
        # Move into center area while continuing right -> no seek, cursor released
        self.engine.process(TouchSample(0, 0.40, 0.65, True, 1, 1.25))
        self.assertFalse(self.engine.is_suppressing())
        self.assertEqual(self.actions.events, [])

        # Continue dragging in center AND even returning to bottom edge stays cancelled until lift
        self.engine.process(TouchSample(0, 0.55, 0.50, True, 1, 1.40))
        self.engine.process(TouchSample(0, 0.70, 0.90, True, 1, 1.55))
        self.assertFalse(self.engine.is_suppressing())
        self.assertEqual(self.actions.events, [])
        self.engine.process(TouchSample(0, 0.70, 0.90, False, 1, 1.60))

        # Left edge (16% -> x <= 0.16): start brightness, drag right into center -> cancels
        self.actions.events.clear()
        self.engine.process(TouchSample(1, 0.05, 0.50, True, 1, 2.00))
        self.engine.process(TouchSample(1, 0.05, 0.40, True, 1, 2.10))
        self.assertTrue(any(e[0] == "brightness" for e in self.actions.events))

        self.actions.events.clear()
        self.engine.process(TouchSample(1, 0.30, 0.30, True, 1, 2.25))
        self.assertFalse(self.engine.is_suppressing())
        self.assertEqual(self.actions.events, [])
        self.engine.process(TouchSample(1, 0.30, 0.30, False, 1, 2.30))

        # Sliding strictly inside bottom edge from left corner to right corner still seeks
        self.actions.events.clear()
        self.engine.process(TouchSample(2, 0.05, 0.92, True, 1, 3.00))
        self.engine.process(TouchSample(2, 0.25, 0.92, True, 1, 3.15))
        self.engine.process(TouchSample(2, 0.55, 0.90, True, 1, 3.30))
        self.assertTrue(self.engine.is_suppressing())
        self.assertGreaterEqual(sum(1 for e in self.actions.events if e[0] == "seek"), 2)
        self.engine.process(TouchSample(2, 0.55, 0.90, False, 1, 3.40))


if __name__ == "__main__":
    unittest.main()
