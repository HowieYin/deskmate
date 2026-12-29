"""CPM Harness tool registry and executor for single-board 松果 CAM DeskMate."""

from __future__ import annotations

from typing import Any, Callable

from deskmate.config import DeskMateConfig
from deskmate.core.storage import DeskMateStore
from deskmate.hal.base import HardwareAdapter, ScreenState
from deskmate.models.minicpm_client import MiniCPMClient


def get_tool_schemas() -> list[dict[str, Any]]:
    """Four onboard OpenAI-compatible tool definitions exposed to MiniCPM5-15B-A2.5B."""
    return [
        {
            "type": "function",
            "function": {
                "name": "set_pet_expression",
                "description": "更新松果 CAM 2.4 寸触摸屏上的桌宠表情与状态文字。",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "expression": {
                            "type": "string",
                            "enum": ["focus", "happy", "angry", "staring", "sleepy", "thirsty", "ocr", "muted"],
                        },
                        "status_text": {"type": "string"},
                    },
                    "required": ["expression", "status_text"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "speak_voice",
                "description": "调用 VoxCPM2 合成指定人设语音并通过板载扬声器播报。",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "text": {"type": "string"},
                        "persona": {"type": "string", "enum": ["strict", "gentle", "dialect"]},
                    },
                    "required": ["text"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "log_hydration",
                "description": "仅当 MiniCPM-V 4.7 视觉确认用户真实端杯喝水后，记录打卡并解除提醒。",
                "parameters": {
                    "type": "object",
                    "properties": {"note": {"type": "string"}},
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "add_sticky_todo",
                "description": "将 MiniCPM-OCR 解析出的手写便利贴待办写入本地 SQLite 清单。",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "content": {"type": "string"},
                        "source": {"type": "string"},
                    },
                    "required": ["content"],
                },
            },
        },
    ]


class CPMHarnessRuntime:
    """Executes tool calls planned by MiniCPM5 against single-board hardware and storage."""

    def __init__(
        self,
        config: DeskMateConfig,
        store: DeskMateStore,
        client: MiniCPMClient,
        hal: HardwareAdapter,
    ) -> None:
        self.config = config
        self.store = store
        self.client = client
        self.hal = hal
        self._handlers: dict[str, Callable[[dict[str, Any], ScreenState], dict[str, Any]]] = {
            "set_pet_expression": self._set_pet_expression,
            "speak_voice": self._speak_voice,
            "log_hydration": self._log_hydration,
            "add_sticky_todo": self._add_sticky_todo,
        }

    def execute_batch(
        self,
        tool_calls: list[dict[str, Any]],
        screen: ScreenState,
    ) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for call in tool_calls:
            name = call.get("name", "")
            args = call.get("arguments") or {}
            handler = self._handlers.get(name)
            if handler is None:
                results.append({"name": name, "ok": False, "error": "Unknown tool"})
                continue
            outcome = handler(args, screen)
            results.append({"name": name, "arguments": args, "ok": True, "result": outcome})
        self.hal.render_screen(screen)
        return results

    def _set_pet_expression(self, args: dict[str, Any], screen: ScreenState) -> dict[str, Any]:
        screen.expression = str(args.get("expression", "focus"))
        screen.status_text = str(args.get("status_text", screen.status_text))
        return {"expression": screen.expression, "status_text": screen.status_text}

    def _speak_voice(self, args: dict[str, Any], screen: ScreenState) -> dict[str, Any]:
        text = str(args.get("text", "")).strip()
        persona = str(args.get("persona", screen.persona))
        if not text:
            return {"skipped": True}
        screen.speech_bubble = text
        if screen.muted:
            return {"muted": True, "text": text}
        payload = self.client.synthesize_voice(text, persona)
        self.hal.play_voice(payload)
        return {"model": payload.get("model"), "engine": payload.get("engine"), "text": text}

    def _log_hydration(self, args: dict[str, Any], screen: ScreenState) -> dict[str, Any]:
        count = self.store.increment_metric("hydration_count", 1)
        screen.mode = "FOCUS"
        return {"hydration_count": count, "note": args.get("note", "")}

    def _add_sticky_todo(self, args: dict[str, Any], screen: ScreenState) -> dict[str, Any]:
        content = str(args.get("content", "")).strip()
        source = str(args.get("source", "ocr"))
        if not content:
            return {"skipped": True}
        self.store.increment_metric("ocr_todos_added", 1)
        return self.store.add_todo(content, source=source)
