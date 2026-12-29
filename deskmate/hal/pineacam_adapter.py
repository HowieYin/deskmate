"""Single-board hardware adapter for 松果 CAM (PineaCAM / Sipeed MaixCAM2).

Uses only onboard camera (8MP), 2.4-inch 640x480 IPS touch screen, and 1W speaker.
Lazy-imports `maix` so importing this module on macOS/Linux without MaixPy succeeds cleanly.
"""

from __future__ import annotations

import base64
import subprocess
import tempfile
from typing import Any

from deskmate.hal.base import HardwareAdapter, ScreenState


class PineaCAMHardwareAdapter(HardwareAdapter):
    """MaixPy / AX630C single-board adapter targeting 640x480 IPS screen, camera, and speaker."""

    def __init__(self, width: int = 640, height: int = 480) -> None:
        self.width = width
        self.height = height
        self._cam: Any = None
        self._disp: Any = None
        self._initialized = False
        self.screen = ScreenState()

    def _lazy_init(self) -> None:
        if self._initialized:
            return
        self._initialized = True
        try:
            from maix import camera, display  # type: ignore[import-not-found]

            self._cam = camera.Camera(self.width, self.height)
            self._disp = display.Display()
        except Exception:
            self._cam = None
            self._disp = None

    def render_screen(self, state: ScreenState) -> None:
        self.screen = state
        self._lazy_init()
        if self._disp is None:
            return
        try:
            from maix import image  # type: ignore[import-not-found]

            img = image.Image(self.width, self.height, image.Format.FMT_RGB888)
            img.draw_rect(0, 0, self.width, self.height, color=image.Color.from_rgb(15, 23, 42), thickness=-1)
            img.draw_string(24, 24, f"DeskMate [{state.mode}]", color=image.Color.from_rgb(248, 250, 252), scale=2)
            img.draw_string(24, 80, f"Mood: {state.expression}", color=image.Color.from_rgb(56, 189, 248), scale=2)
            img.draw_string(24, 140, state.status_text, color=image.Color.from_rgb(226, 232, 240), scale=1.5)
            if state.speech_bubble:
                img.draw_string(24, 220, state.speech_bubble[:40], color=image.Color.from_rgb(253, 224, 71), scale=1.4)
            self._disp.show(img)
        except Exception:
            pass

    def play_voice(self, voice_payload: dict[str, Any]) -> None:
        audio_b64 = voice_payload.get("audio_b64")
        if not audio_b64:
            return
        try:
            raw = base64.b64decode(audio_b64)
            with tempfile.NamedTemporaryFile(suffix=".mp3", delete=True) as tmp:
                tmp.write(raw)
                tmp.flush()
                subprocess.run(["aplay", "-q", tmp.name], check=False)
        except Exception:
            pass

    def capture_frame_b64(self) -> str | None:
        self._lazy_init()
        if self._cam is None:
            return None
        try:
            frame = self._cam.read()
            jpg = frame.to_jpeg(quality=75)
            return base64.b64encode(jpg.to_bytes()).decode("ascii")
        except Exception:
            return None
