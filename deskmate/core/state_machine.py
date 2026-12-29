"""DeskMateEngine: MiniCPM-first semantic orchestration with strict real-mode telemetry."""

from __future__ import annotations

from dataclasses import asdict
import threading
import time
from typing import Any

from deskmate.config import DeskMateConfig, VALID_PERSONAS
from deskmate.core.storage import DeskMateStore
from deskmate.hal.base import FrameSampleEvent, HardwareAdapter, ScreenState
from deskmate.models.minicpm_client import MiniCPMClient, get_persona_line
from deskmate.skills.deskmate_harness import CPMHarnessRuntime, get_tool_schemas


class DeskMateEngine:
    """Routes camera frames directly to MiniCPM-V 4.7 / MiniCPM-OCR -> MiniCPM5 -> VoxCPM2."""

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
        self.harness = CPMHarnessRuntime(config=config, store=store, client=client, hal=hal)
        self._lock = threading.Lock()
        self.last_telemetry: list[dict[str, Any]] = []
        self.screen = ScreenState(persona=config.persona)
        self.hal.render_screen(self.screen)

    def _record_telemetry(self, entry: dict[str, Any]) -> None:
        item = {
            "ts": time.time(),
            **entry,
        }
        self.last_telemetry.insert(0, item)
        if len(self.last_telemetry) > 12:
            self.last_telemetry = self.last_telemetry[:12]

    def _state_snapshot(self) -> dict[str, Any]:
        return {
            "mode": self.screen.mode,
            "expression": self.screen.expression,
            "persona": self.screen.persona,
            "muted": self.screen.muted,
            "status_text": self.screen.status_text,
            "metrics": self.store.get_metrics(),
            "pending_todos": sum(1 for t in self.store.list_todos() if t["status"] == "pending"),
        }

    def get_full_state(self) -> dict[str, Any]:
        with self._lock:
            return {
                "screen": asdict(self.screen),
                "metrics": self.store.get_metrics(),
                "mock_mode": self.config.mock_mode,
                "strict_real_mode": self.config.strict_real_mode,
                "base_url": self.config.base_url,
                "trace_log_path": self.config.trace_log_path,
                "models": {
                    "vision": self.config.v_model,
                    "ocr": self.config.ocr_model,
                    "agent": self.config.llm_model,
                    "voice": self.config.vox_model,
                },
                "todos": self.store.list_todos(),
                "events": self.store.get_recent_events(limit=18),
                "telemetry": list(self.last_telemetry),
            }

    def probe_api(self) -> dict[str, Any]:
        res = self.client.list_models()
        with self._lock:
            self._record_telemetry(
                {
                    "stage": "probe_models",
                    "model": "GET /models",
                    "ok": res.get("ok", False),
                    "mock": res.get("mock", self.config.mock_mode),
                    "http_status": res.get("http_status"),
                    "latency_ms": res.get("latency_ms", 0.0),
                    "raw_json": {"models": res.get("models", [])[:15]},
                    "error": res.get("error", ""),
                }
            )
        return res

    def handle_frame_sample(self, event: FrameSampleEvent) -> dict[str, Any]:
        with self._lock:
            self.screen.updated_at = time.time()

            # 1) Sticky note OCR flow
            if event.scene_hint == "sticky_note":
                return self._run_ocr_flow(event.image_b64, source="camera_ocr")

            # 2) Core semantic understanding with MiniCPM-V 4.7
            image_b64 = event.image_b64 or self.hal.capture_frame_b64()
            observation = self.client.analyze_desk_scene(
                image_b64=image_b64,
                scene_hint=event.scene_hint,
                context=self._state_snapshot(),
            )
            observation["type"] = "vision"

            self._record_telemetry(
                {
                    "stage": "vision",
                    "model": observation.get("model", self.config.v_model),
                    "ok": observation.get("ok", True),
                    "mock": observation.get("mock", self.config.mock_mode),
                    "http_status": observation.get("http_status"),
                    "latency_ms": observation.get("latency_ms", 0.0),
                    "scene_hint_used": observation.get("scene_hint_used", False),
                    "raw_json": {
                        k: v
                        for k, v in observation.items()
                        if k not in ("raw_response", "raw_body", "type")
                    },
                    "error": observation.get("error", ""),
                }
            )

            # Strict real mode: surface error explicitly, NEVER silently fall back to mock
            if observation.get("ok") is False:
                status_label = observation.get("http_status") or "ERR"
                self.screen.expression = "staring"
                self.screen.status_text = f"API 调用失败 ({status_label}) · 未静默回退"
                self.screen.speech_bubble = ""
                self.hal.render_screen(self.screen)
                self.store.log_event(
                    source="camera->api_error",
                    event_type=event.scene_hint,
                    model_used=str(observation.get("model", self.config.v_model)),
                    payload=observation,
                    action_taken=f"真实调用失败（未回退 Mock）: {observation.get('error', '')}",
                )
                return {
                    "ok": False,
                    "observation": observation,
                    "error": observation.get("error", "API error"),
                    "state": self._state_snapshot(),
                }

            self.store.increment_metric("focus_checks", 1)
            if observation.get("phone_present") and not observation.get("is_distracted"):
                self.store.increment_metric("false_alarms_avoided", 1)
            elif observation.get("activity") == "phone" and observation.get("is_distracted"):
                self.store.increment_metric("distractions_caught", 1)
            elif observation.get("activity") == "slouch" and not observation.get("posture_ok"):
                self.store.increment_metric("posture_fixes", 1)

            # 3) Tool-calling decision with MiniCPM5-15B-A2.5B
            tool_calls, agent_tel = self.client.decide_agent_actions(
                state_snapshot=self._state_snapshot(),
                observation=observation,
                tools=get_tool_schemas(),
            )
            self._record_telemetry(
                {
                    "stage": "agent",
                    "model": agent_tel.get("model", self.config.llm_model),
                    "ok": agent_tel.get("ok", True),
                    "mock": agent_tel.get("mock", self.config.mock_mode),
                    "http_status": agent_tel.get("http_status"),
                    "latency_ms": agent_tel.get("latency_ms", 0.0),
                    "raw_json": {"tool_calls": tool_calls},
                    "error": agent_tel.get("error", ""),
                }
            )
            if agent_tel.get("ok") is False:
                self.screen.expression = "staring"
                self.screen.status_text = f"Agent 调用失败 ({agent_tel.get('http_status') or 'ERR'})"
                self.hal.render_screen(self.screen)
                self.store.log_event(
                    source="agent->api_error",
                    event_type=event.scene_hint,
                    model_used=str(agent_tel.get("model", self.config.llm_model)),
                    payload={"observation": observation, "agent_telemetry": agent_tel},
                    action_taken=f"Agent 调用失败（未回退 Mock）: {agent_tel.get('error', '')}",
                )
                return {
                    "ok": False,
                    "observation": observation,
                    "agent_telemetry": agent_tel,
                    "error": agent_tel.get("error", "Agent API error"),
                    "state": self._state_snapshot(),
                }

            tool_results = self.harness.execute_batch(tool_calls, self.screen)
            action_summary = ", ".join(tc.get("name", "") for tc in tool_calls)

            self.store.log_event(
                source="camera->minicpm",
                event_type=event.scene_hint,
                model_used=f"{observation.get('model', self.config.v_model)} -> {agent_tel.get('model', self.config.llm_model)}",
                payload={"observation": observation, "tool_calls": tool_calls},
                action_taken=f"{observation.get('summary', '')} [{action_summary}]",
            )
            return {
                "ok": True,
                "observation": observation,
                "agent_telemetry": agent_tel,
                "tool_results": tool_results,
                "state": self._state_snapshot(),
            }

    def _run_ocr_flow(self, image_b64: str | None, source: str) -> dict[str, Any]:
        ocr_result = self.client.parse_sticky_note(image_b64 or self.hal.capture_frame_b64())
        observation = dict(ocr_result)
        observation["type"] = "ocr"

        self._record_telemetry(
            {
                "stage": "ocr",
                "model": ocr_result.get("model", self.config.ocr_model),
                "ok": ocr_result.get("ok", True),
                "mock": ocr_result.get("mock", self.config.mock_mode),
                "http_status": ocr_result.get("http_status"),
                "latency_ms": ocr_result.get("latency_ms", 0.0),
                "raw_json": {k: v for k, v in ocr_result.items() if k not in ("raw_response", "raw_body")},
                "error": ocr_result.get("error", ""),
            }
        )

        if ocr_result.get("ok") is False:
            self.screen.expression = "staring"
            self.screen.status_text = f"OCR 失败 ({ocr_result.get('http_status') or 'ERR'}) · 未静默回退"
            self.hal.render_screen(self.screen)
            self.store.log_event(
                source=f"{source}->api_error",
                event_type="sticky_note_ocr",
                model_used=str(ocr_result.get("model", self.config.ocr_model)),
                payload=ocr_result,
                action_taken=f"OCR 调用失败（未回退 Mock）: {ocr_result.get('error', '')}",
            )
            return {"ok": False, "ocr": ocr_result, "error": ocr_result.get("error", "OCR error")}

        tool_calls, agent_tel = self.client.decide_agent_actions(
            state_snapshot=self._state_snapshot(),
            observation=observation,
            tools=get_tool_schemas(),
        )
        self._record_telemetry(
            {
                "stage": "agent",
                "model": agent_tel.get("model", self.config.llm_model),
                "ok": agent_tel.get("ok", True),
                "mock": agent_tel.get("mock", self.config.mock_mode),
                "http_status": agent_tel.get("http_status"),
                "latency_ms": agent_tel.get("latency_ms", 0.0),
                "raw_json": {"tool_calls": tool_calls},
                "error": agent_tel.get("error", ""),
            }
        )
        tool_results = self.harness.execute_batch(tool_calls, self.screen)
        self.store.log_event(
            source=source,
            event_type="sticky_note_ocr",
            model_used=f"{ocr_result.get('model', self.config.ocr_model)} -> {agent_tel.get('model', self.config.llm_model)}",
            payload={"ocr": ocr_result, "tool_calls": tool_calls},
            action_taken=f"解析并新增 {len(ocr_result.get('todos', []))} 条待办",
        )
        return {
            "ok": True,
            "ocr": ocr_result,
            "agent_telemetry": agent_tel,
            "tool_results": tool_results,
            "state": self._state_snapshot(),
        }

    def handle_touch_action(self, action: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = payload or {}
        with self._lock:
            self.screen.updated_at = time.time()

            if action == "toggle_focus":
                if self.screen.mode == "FOCUS":
                    self.screen.mode = "BREAK"
                    self.screen.expression = "sleepy"
                    self.screen.status_text = "休息模式"
                else:
                    self.screen.mode = "FOCUS"
                    self.screen.expression = "focus"
                    self.screen.status_text = "专注模式"
                self.hal.render_screen(self.screen)
                self.store.log_event(
                    source="touch",
                    event_type="toggle_focus",
                    model_used="StateMachine",
                    action_taken=f"切换模式为 {self.screen.mode}",
                )
                return {"mode": self.screen.mode}

            if action == "hydration_check":
                self.screen.mode = "HYDRATION_CHECK"
                self.screen.expression = "thirsty"
                self.screen.status_text = "等待 MiniCPM-V 核验真喝水"
                prompt = get_persona_line(self.screen.persona, "hydration_prompt")
                self.screen.speech_bubble = prompt
                if not self.screen.muted:
                    self.hal.play_voice(self.client.synthesize_voice(prompt, self.screen.persona))
                self.hal.render_screen(self.screen)
                self.store.log_event(
                    source="touch",
                    event_type="hydration_check",
                    model_used=self.config.vox_model,
                    action_taken="进入喝水核验状态，等待 MiniCPM-V 确认",
                )
                return {"mode": self.screen.mode, "speech": prompt}

            if action == "scan_note":
                return self._run_ocr_flow(payload.get("image_b64"), source="touch_ocr")

            if action == "cycle_persona":
                idx = VALID_PERSONAS.index(self.screen.persona) if self.screen.persona in VALID_PERSONAS else 0
                next_persona = VALID_PERSONAS[(idx + 1) % len(VALID_PERSONAS)]
                self.screen.persona = next_persona
                label_map = {"strict": "毒舌监工已上线", "gentle": "温柔鼓励模式已开启", "dialect": "川渝方言搭子来咯"}
                self.screen.status_text = label_map[next_persona]
                self.screen.speech_bubble = label_map[next_persona]
                if not self.screen.muted:
                    self.hal.play_voice(self.client.synthesize_voice(label_map[next_persona], next_persona))
                self.hal.render_screen(self.screen)
                self.store.log_event(
                    source="touch",
                    event_type="cycle_persona",
                    model_used=self.config.vox_model,
                    action_taken=f"切换 VoxCPM2 声线人设为 {next_persona}",
                )
                return {"persona": next_persona}

            if action == "toggle_mute":
                self.screen.muted = not self.screen.muted
                if self.screen.muted:
                    self.screen.expression = "muted"
                    self.screen.status_text = "已静音"
                    self.screen.speech_bubble = ""
                else:
                    self.screen.expression = "focus"
                    self.screen.status_text = "已恢复语音提醒"
                self.hal.render_screen(self.screen)
                self.store.log_event(
                    source="touch",
                    event_type="toggle_mute",
                    model_used="StateMachine",
                    action_taken="已静音" if self.screen.muted else "已恢复语音",
                )
                return {"muted": self.screen.muted}

            if action == "complete_todo":
                todo_id = int(payload.get("id", 0))
                updated = self.store.toggle_todo(todo_id)
                if updated and updated["status"] == "done":
                    self.screen.expression = "happy"
                    self.screen.status_text = "完成一项待办！"
                    self.hal.render_screen(self.screen)
                return {"todo": updated}

            if action == "reset_demo":
                self.store.reset_all()
                self.last_telemetry = []
                self.screen = ScreenState(persona=self.config.persona)
                self.hal.render_screen(self.screen)
                return {"reset": True}

            return {"action": action, "ignored": True}
