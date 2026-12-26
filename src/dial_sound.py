import io
import math
import os
import struct
import sys
import tempfile
import threading
import time
import wave

try:
    import winsound
except ImportError:  # pragma: no cover
    winsound = None

# Native Windows mixer format (zero resampling latency on Realtek / USB Audio)
SAMPLE_RATE = 48000
WIN_NAV_WAV = r"C:\Windows\Media\Windows Navigation Start.wav"

DIAL_SOUND_STYLES = [
    ("felt", "Warm Felt (Calm Soft Tick)"),
    ("bamboo", "Bamboo Drop (Zen Marimba)"),
    ("brass", "Brass Detent (Soft Watch)"),
    ("windows", "Windows Click (Navigation Start)"),
]

_VALID_STYLE_IDS = {sid for sid, _ in DIAL_SOUND_STYLES}


def _get_tick_dir() -> str:
    base = (
        os.path.dirname(os.path.abspath(sys.executable))
        if getattr(sys, "frozen", False)
        else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    )
    d = os.path.join(base, "assets", "ticks")
    try:
        os.makedirs(d, exist_ok=True)
        return d
    except OSError:
        d = os.path.join(tempfile.gettempdir(), "cornerpad_ticks")
        os.makedirs(d, exist_ok=True)
        return d


def synthesize_dial_tick_wav(
    style: str = "felt",
    pitch_scale: float = 1.0,
    volume: float = 0.60,
) -> bytes:
    """
    Synthesizes a warm, velvety, soothing 48kHz STEREO tactile tick tailored to unprompted.cool.
    Uses rounded attacks and pure organic harmonics — zero harsh noise or shrill clicks.
    """
    if style == "bamboo":
        # Gentle hollow marimba / kalimba droplet
        dur_ms = 58.0
        attack_ms = 2.0
        f1 = 490.0 * pitch_scale
        f2 = 980.0 * pitch_scale
        f3 = 1470.0 * pitch_scale
        d1, d2, d3 = 4.2, 8.0, 14.0
        w1, w2, w3 = 0.78, 0.24, 0.06
        pitch_dip = 1.03
    elif style == "brass":
        # Quiet luxury analog brass watch / camera ring detent
        dur_ms = 34.0
        attack_ms = 0.9
        f1 = 680.0 * pitch_scale
        f2 = 1360.0 * pitch_scale
        f3 = 2040.0 * pitch_scale
        d1, d2, d3 = 6.8, 13.0, 22.0
        w1, w2, w3 = 0.66, 0.28, 0.10
        pitch_dip = 1.08
    else:  # "felt" — velvety muted felt-piano / wooden desk tap
        dur_ms = 48.0
        attack_ms = 2.2
        f1 = 360.0 * pitch_scale
        f2 = 720.0 * pitch_scale
        f3 = 1080.0 * pitch_scale
        d1, d2, d3 = 5.0, 10.5, 18.0
        w1, w2, w3 = 0.80, 0.20, 0.05
        pitch_dip = 1.04

    num_samples = max(256, int(SAMPLE_RATE * (dur_ms / 1000.0)))
    attack_samples = max(16, int(SAMPLE_RATE * (attack_ms / 1000.0)))
    lead_pad = int(SAMPLE_RATE * 0.002)
    tail_pad = int(SAMPLE_RATE * 0.028)

    raw: list[float] = []
    peak = 0.0
    p1 = p2 = p3 = 0.0

    for i in range(num_samples):
        t = i / num_samples
        # Smooth raised-cosine attack eliminates any harsh pop
        if i < attack_samples:
            attack = 0.5 * (1.0 - math.cos(math.pi * (i / attack_samples)))
        else:
            attack = 1.0

        # Subtle organic wooden pitch settle (tiny 3–8%, NOT a sci-fi chirp)
        inst_scale = 1.0 + (pitch_dip - 1.0) * math.exp(-t * 14.0)
        p1 += (2.0 * math.pi * f1 * inst_scale) / SAMPLE_RATE
        p2 += (2.0 * math.pi * f2 * inst_scale) / SAMPLE_RATE
        p3 += (2.0 * math.pi * f3 * inst_scale) / SAMPLE_RATE

        sig = (
            w1 * math.sin(p1) * math.exp(-t * d1)
            + w2 * math.sin(p2) * math.exp(-t * d2)
            + w3 * math.sin(p3) * math.exp(-t * d3)
        ) * attack

        raw.append(sig)
        if abs(sig) > peak:
            peak = abs(sig)

    # Comfortable, clearly audible, never startling
    norm = (0.88 * max(0.10, min(1.0, volume))) / max(1e-6, peak)

    frames = bytearray()
    frames.extend(b"\x00\x00\x00\x00" * lead_pad)
    for s in raw:
        pcm = max(-32767, min(32767, int(s * norm * 32767)))
        frames.extend(struct.pack("<hh", pcm, pcm))
    frames.extend(b"\x00\x00\x00\x00" * tail_pad)

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(bytes(frames))
    return buf.getvalue()


class DialSoundPlayer:
    """Warm, soothing, non-blocking 48kHz stereo tactile tick player."""

    def __init__(
        self,
        enabled: bool = True,
        volume: float = 0.60,
        style: str = "felt",
        min_interval_ms: float = 55.0,
    ) -> None:
        self._lock = threading.Lock()
        self.enabled = enabled
        self._volume = max(0.05, min(1.0, volume))
        self._style = style if style in _VALID_STYLE_IDS else "felt"
        self._min_interval = min_interval_ms / 1000.0
        self._last_played = 0.0
        self._tick_dir = _get_tick_dir()
        self._paths: dict[tuple[str, int], str] = {}
        self._rebuild_files()

    def _cleanup_stale_files(self, active_style: str) -> None:
        """Removes WAV tick files left behind by previously selected styles."""
        keep_prefix = f"v3_{active_style}_"
        try:
            for name in os.listdir(self._tick_dir):
                if not name.endswith(".wav"):
                    continue
                if active_style == "windows" or not name.startswith(keep_prefix):
                    try:
                        os.remove(os.path.join(self._tick_dir, name))
                    except OSError:
                        pass
        except OSError:
            pass

    def _rebuild_files(self) -> None:
        self._cleanup_stale_files(self._style)
        if self._style == "windows" and os.path.exists(WIN_NAV_WAV):
            self._paths = {
                (k, d): WIN_NAV_WAV
                for k in ("brightness", "volume", "seek", "generic")
                for d in (1, -1)
            }
            return

        v = self._volume
        s = self._style if self._style in ("felt", "bamboo", "brass") else "felt"
        # Gentle musical pentatonic-inspired ratios so sliding feels serene and cohesive
        pitch_map = {
            ("brightness", 1): 1.00,
            ("brightness", -1): 0.89,
            ("volume", 1): 1.12,
            ("volume", -1): 1.00,
            ("seek", 1): 1.26,
            ("seek", -1): 1.12,
            ("generic", 1): 1.06,
            ("generic", -1): 0.94,
        }
        new_paths: dict[tuple[str, int], str] = {}
        for (kind, d), pitch in pitch_map.items():
            wav_bytes = synthesize_dial_tick_wav(style=s, pitch_scale=pitch, volume=v)
            tag = "up" if d > 0 else "dn"
            path = os.path.join(self._tick_dir, f"v3_{s}_{kind}_{tag}.wav")
            try:
                with open(path, "wb") as f:
                    f.write(wav_bytes)
                new_paths[(kind, d)] = path
            except OSError:
                pass
        self._paths = new_paths

    def configure(self, enabled: bool, volume: float, style: str = "felt") -> None:
        new_vol = max(0.05, min(1.0, volume))
        new_style = style if style in _VALID_STYLE_IDS else "felt"
        with self._lock:
            self.enabled = enabled
            if abs(new_vol - self._volume) >= 0.03 or new_style != self._style:
                self._volume = new_vol
                self._style = new_style
                self._rebuild_files()

    def play(self, kind: str = "generic", direction: int = 1, force: bool = False) -> bool:
        if not winsound:
            return False
        if not force and not self.enabled:
            return False
        now = time.monotonic()
        with self._lock:
            if not force and (now - self._last_played) < self._min_interval:
                return False
            self._last_played = now
            d = 1 if direction >= 0 else -1
            path = self._paths.get((kind, d)) or self._paths.get(("generic", d))
            if not path or not os.path.exists(path):
                return False

        try:
            winsound.PlaySound(
                path,
                winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
            )
            return True
        except Exception:
            return False
