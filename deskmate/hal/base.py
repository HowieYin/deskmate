"""Hardware Abstraction Layer (HAL) for single-board 松果 CAM (zero external peripherals)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
import time
from typing import Any


@dataclass
class ScreenState:
    mode: str = "FOCUS"  # FOCUS | BREAK | HYDRATION_CHECK
    expression: str = "focus"  # focus | happy | angry | staring | sleepy | thirsty | ocr | muted
    status_text: str = "MiniCPM 视觉主链路已就绪"
    speech_bubble: str = ""
    persona: str = "dialect"
    muted: bool = False
    last_voice: dict[str, Any] = field(default_factory=dict)
    updated_at: float = field(default_factory=time.time)


@dataclass
class FrameSampleEvent:
    """Camera frame sampled on interval/motion and judged directly by MiniCPM."""

    scene_hint: str  # phone_on_desk_studying | phone_scrolling | posture_slouch | cup_drinking | empty_hand | sticky_note
    image_b64: str | None = None
    timestamp: float = field(default_factory=time.time)
    meta: dict[str, Any] = field(default_factory=dict)


class HardwareAdapter(ABC):
    """Unified single-board interface: 8MP camera, 640x480 IPS touch screen, speaker."""

    @abstractmethod
    def render_screen(self, state: ScreenState) -> None:
        raise NotImplementedError

    @abstractmethod
    def play_voice(self, voice_payload: dict[str, Any]) -> None:
        raise NotImplementedError

    @abstractmethod
    def capture_frame_b64(self) -> str | None:
        raise NotImplementedError
