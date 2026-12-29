"""Simulated single-board adapter for the 640x480 Web IPS Touchscreen simulator."""

from __future__ import annotations

from dataclasses import asdict
import threading
from typing import Any

from deskmate.hal.base import HardwareAdapter, ScreenState


class SimHardwareAdapter(HardwareAdapter):
    """Stores live simulated screen and speaker state for the browser UI."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.screen = ScreenState()
        self.last_voice: dict[str, Any] = {}
        self.voice_seq = 0

    def render_screen(self, state: ScreenState) -> None:
        with self._lock:
            self.screen = state

    def play_voice(self, voice_payload: dict[str, Any]) -> None:
        with self._lock:
            self.voice_seq += 1
            enriched = dict(voice_payload)
            enriched["seq"] = self.voice_seq
            self.last_voice = enriched
            self.screen.last_voice = enriched

    def capture_frame_b64(self) -> str | None:
        return None

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "screen": asdict(self.screen),
                "last_voice": dict(self.last_voice),
                "voice_seq": self.voice_seq,
            }
