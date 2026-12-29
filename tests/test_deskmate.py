"""Automated unit and HTTP smoke tests for single-board 松果 CAM DeskMate."""

from __future__ import annotations

import json
import os
import sys
import threading
import unittest
import urllib.request

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from deskmate.config import DeskMateConfig
from deskmate.core.state_machine import DeskMateEngine
from deskmate.core.storage import DeskMateStore
from deskmate.hal.base import FrameSampleEvent
from deskmate.hal.pineacam_adapter import PineaCAMHardwareAdapter
from deskmate.hal.sim_adapter import SimHardwareAdapter
from deskmate.models.minicpm_client import MiniCPMClient
from deskmate.web.server import DeskMateWebServer


class DeskMateTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.config = DeskMateConfig.from_env(force_mock=True, db_path=":memory:")
        self.store = DeskMateStore(":memory:")
        self.client = MiniCPMClient(self.config)
        self.hal = SimHardwareAdapter()
        self.engine = DeskMateEngine(
            config=self.config,
            store=self.store,
            client=self.client,
            hal=self.hal,
        )

    def tearDown(self) -> None:
        self.store.close()

    def test_phone_semantic_contrast(self) -> None:
        res_study = self.engine.handle_frame_sample(FrameSampleEvent(scene_hint="phone_on_desk_studying"))
        self.assertTrue(res_study["observation"]["phone_present"])
        self.assertFalse(res_study["observation"]["is_distracted"])
        self.assertEqual(self.engine.screen.expression, "focus")
        self.assertEqual(self.store.get_metrics()["false_alarms_avoided"], 1)
        self.assertEqual(self.store.get_metrics()["distractions_caught"], 0)

        res_scroll = self.engine.handle_frame_sample(FrameSampleEvent(scene_hint="phone_scrolling"))
        self.assertTrue(res_scroll["observation"]["is_distracted"])
        self.assertEqual(self.engine.screen.expression, "angry")
        self.assertEqual(self.store.get_metrics()["distractions_caught"], 1)
        self.assertEqual(self.store.get_metrics()["focus_checks"], 2)

    def test_posture_slouch_alert(self) -> None:
        res = self.engine.handle_frame_sample(FrameSampleEvent(scene_hint="posture_slouch"))
        self.assertFalse(res["observation"]["posture_ok"])
        self.assertEqual(self.engine.screen.expression, "staring")
        self.assertEqual(self.store.get_metrics()["posture_fixes"], 1)

    def test_hydration_verification_loop(self) -> None:
        self.engine.handle_touch_action("hydration_check")
        self.assertEqual(self.engine.screen.mode, "HYDRATION_CHECK")
        self.assertEqual(self.engine.screen.expression, "thirsty")

        self.engine.handle_frame_sample(FrameSampleEvent(scene_hint="empty_hand"))
        self.assertEqual(self.engine.screen.mode, "HYDRATION_CHECK")
        self.assertEqual(self.store.get_metrics()["hydration_count"], 0)

        self.engine.handle_frame_sample(FrameSampleEvent(scene_hint="cup_drinking"))
        self.assertEqual(self.engine.screen.mode, "FOCUS")
        self.assertEqual(self.engine.screen.expression, "happy")
        self.assertEqual(self.store.get_metrics()["hydration_count"], 1)

    def test_sticky_note_ocr_to_todos(self) -> None:
        res = self.engine.handle_touch_action("scan_note")
        self.assertGreaterEqual(len(res["ocr"]["todos"]), 3)
        todos = self.store.list_todos()
        self.assertGreaterEqual(len(todos), 3)
        self.assertGreaterEqual(self.store.get_metrics()["ocr_todos_added"], 3)

        first_id = todos[0]["id"]
        toggled = self.engine.handle_touch_action("complete_todo", {"id": first_id})
        self.assertEqual(toggled["todo"]["status"], "done")

    def test_persona_and_mute(self) -> None:
        p1 = self.engine.handle_touch_action("cycle_persona")["persona"]
        p2 = self.engine.handle_touch_action("cycle_persona")["persona"]
        self.assertNotEqual(p1, p2)

        muted = self.engine.handle_touch_action("toggle_mute")["muted"]
        self.assertTrue(muted)
        self.assertEqual(self.engine.screen.expression, "muted")

        muted2 = self.engine.handle_touch_action("toggle_mute")["muted"]
        self.assertFalse(muted2)
        self.assertEqual(self.engine.screen.expression, "focus")

    def test_parse_ocr_markdown_todos(self) -> None:
        md = "# 今日待办\n\n1. 完成松果CAM真机联调\n2. 补交真实API实测视频\n3. 1月15日前提交火种计划"
        todos = MiniCPMClient._parse_ocr_markdown_todos(md)
        self.assertEqual(
            todos,
            ["完成松果CAM真机联调", "补交真实API实测视频", "1月15日前提交火种计划"],
        )

    def test_open_camera_prompt_has_no_preset_hint(self) -> None:
        prompt, hint_used = MiniCPMClient._build_open_vision_prompt("open_camera", {"mode": "FOCUS"})
        self.assertFalse(hint_used)
        self.assertNotIn("调试提示", prompt)
        self.assertNotIn("phone_scrolling", prompt)

        prompt2, hint_used2 = MiniCPMClient._build_open_vision_prompt("phone_scrolling", {"mode": "FOCUS"})
        self.assertTrue(hint_used2)
        self.assertIn("phone_scrolling", prompt2)

    def test_real_mode_never_silently_falls_back_to_mock(self) -> None:
        real_cfg = DeskMateConfig(
            api_key="dummy-key-for-error-test",
            base_url="http://127.0.0.1:1/v1",
            mock_mode=False,
            db_path=":memory:",
            trace_log_path="",
            request_timeout=2,
        )
        real_store = DeskMateStore(":memory:")
        try:
            real_engine = DeskMateEngine(
                config=real_cfg,
                store=real_store,
                client=MiniCPMClient(real_cfg),
                hal=SimHardwareAdapter(),
            )
            res = real_engine.handle_frame_sample(FrameSampleEvent(scene_hint="open_camera"))
            self.assertFalse(res["ok"])
            self.assertFalse(res["observation"]["mock"])
            self.assertFalse(res["observation"]["fallback_used"])
            self.assertTrue(bool(res["observation"]["error"]))
            self.assertGreaterEqual(res["observation"]["latency_ms"], 0.0)
            self.assertIn("未静默回退", real_engine.screen.status_text)

            state = real_engine.get_full_state()
            self.assertEqual(state["metrics"]["focus_checks"], 0)
            self.assertGreaterEqual(len(state["telemetry"]), 1)
            self.assertFalse(state["telemetry"][0]["ok"])
            self.assertFalse(state["telemetry"][0]["mock"])
        finally:
            real_store.close()

    def test_telemetry_recorded_in_state(self) -> None:
        self.engine.handle_frame_sample(FrameSampleEvent(scene_hint="phone_on_desk_studying"))
        tel = self.engine.get_full_state()["telemetry"]
        self.assertGreaterEqual(len(tel), 2)
        self.assertIn("model", tel[0])
        self.assertIn("latency_ms", tel[0])
        self.assertIn("mock", tel[0])
        self.assertIn("ok", tel[0])

    def test_pineacam_adapter_lazy_import_safe(self) -> None:
        adapter = PineaCAMHardwareAdapter()
        self.assertIsNone(adapter.capture_frame_b64())

    def test_web_server_http_smoke(self) -> None:
        server = DeskMateWebServer(engine=self.engine, host="127.0.0.1", port=0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.actual_port}"
            with urllib.request.urlopen(f"{base}/api/state", timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                data = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(data["mock_mode"])
                self.assertIn("telemetry", data)

            with urllib.request.urlopen(f"{base}/api/probe", timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                data = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(data["probe"]["mock"])

            req = urllib.request.Request(
                f"{base}/api/trigger/frame",
                data=json.dumps({"scene_hint": "phone_on_desk_studying"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                data = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(data["state"]["metrics"]["false_alarms_avoided"], 1)
                self.assertEqual(data["state"]["screen"]["expression"], "focus")

            with urllib.request.urlopen(f"{base}/", timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                html = resp.read().decode("utf-8")
                self.assertIn("DeskMate", html)
                self.assertIn("开放判别", html)
        finally:
            server.shutdown()


if __name__ == "__main__":
    unittest.main()
