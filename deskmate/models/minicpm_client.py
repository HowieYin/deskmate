"""Zero-dependency OpenAI-compatible MiniCPM client (MAP API + deterministic mock).

Core semantic pipeline:
- MiniCPM-V 4.7: context-aware focus vs phone-scrolling, posture, and true drinking verification.
- MiniCPM-OCR: handwritten sticky note -> structured todos.
- MiniCPM5-15B-A2.5B: Tool Calling planner driving single-board 松果 CAM feedback.
- VoxCPM2: multi-persona voice synthesis (strict / gentle / dialect).
"""

from __future__ import annotations

import base64
import json
import urllib.error
import urllib.request
from typing import Any

from deskmate.config import DeskMateConfig


PERSONA_LINES: dict[str, dict[str, str]] = {
    "strict": {
        "slouch": "背挺直！才坐多久就弯成虾米了，立刻抬头挺胸。",
        "phone": "抓包！正在持续刷手机，马上放下手机回到任务。",
        "hydration_prompt": "到点补水了。把水杯端到镜头前喝一口，我亲眼确认。",
        "hydration_done": "不错，这次真喝了。继续保持节奏，别松懈。",
        "hydration_miss": "没看到真实喝水动作，别想蒙混过关，端起杯子再来一次。",
        "ocr_done": "便利贴已解析完毕，{count} 条待办已入库，开始逐个击破。",
    },
    "gentle": {
        "slouch": "稍微挺直一下肩膀吧，深呼吸放松下颈椎，我会陪着你哦。",
        "phone": "好像被手机吸引注意力啦，先收起手机回到眼前的任务好不好？",
        "hydration_prompt": "该喝口温水啦，举起水杯喝一口让我看到就为你点赞~",
        "hydration_done": "真棒，已经补充水分啦！继续元气满满地专注吧。",
        "hydration_miss": "还没有看到你喝水呢，照顾好自己，先喝一小口吧~",
        "ocr_done": "帮你把便利贴整理好啦，新增 {count} 条待办，一步一步来不着急。",
    },
    "dialect": {
        "slouch": "哎哟，腰杆咋又弯成弓咯！快点挺直，莫把脖子搞痛咯！",
        "phone": "抓现行！说好认真干活，咋又偷摸刷手机咯？快放爪！",
        "hydration_prompt": "喝水咯喝水咯！把杯子端到镜头前整一口，我亲眼看着才算数哈。",
        "hydration_done": "巴适得很！真喝水了，继续加油干！",
        "hydration_miss": "莫哄我哈，我没看见你真喝水，快端起来整一口！",
        "ocr_done": "搞定！便利贴扫清楚咯，帮你记了 {count} 条待办，按顺序收拾它们！",
    },
}


def get_persona_line(persona: str, key: str, **kwargs: Any) -> str:
    bank = PERSONA_LINES.get(persona, PERSONA_LINES["dialect"])
    template = bank.get(key, PERSONA_LINES["dialect"].get(key, ""))
    return template.format(**kwargs) if kwargs else template


class MiniCPMClient:
    """Calls MiniCPM-V 4.7, MiniCPM-OCR, MiniCPM5-15B-A2.5B, and VoxCPM2."""

    def __init__(self, config: DeskMateConfig) -> None:
        self.config = config

    def _post_json(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        url = f"{self.config.base_url}{path}"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.config.api_key}",
        }
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=self.config.request_timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _build_image_content(self, prompt: str, image_b64: str | None) -> list[dict[str, Any]]:
        content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        if image_b64:
            url = image_b64 if image_b64.startswith("data:") else f"data:image/jpeg;base64,{image_b64}"
            content.append({"type": "image_url", "image_url": {"url": url}})
        return content

    @staticmethod
    def _extract_json(text: str) -> dict[str, Any]:
        text = text.strip()
        if text.startswith("```"):
            lines = text.splitlines()
            if len(lines) >= 3:
                text = "\n".join(lines[1:-1]).strip()
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            text = text[start : end + 1]
        return json.loads(text)

    def analyze_desk_scene(
        self,
        image_b64: str | None,
        scene_hint: str,
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """MiniCPM-V 4.7: Semantic judgement (focus vs scrolling, posture, drinking verification)."""
        if self.config.mock_mode:
            return self._mock_analyze_scene(scene_hint, context or {})

        prompt = (
            "你是松果 CAM 桌宠工位官 DeskMate 的核心视觉语义判断模型。"
            "请结合桌面多元素与人物行为上下文，而非简单物体出现与否，返回严格 JSON：\n"
            '{"activity": "focus|phone|slouch|drinking|idle", '
            '"phone_present": bool, "is_distracted": bool, "posture_ok": bool, '
            '"drinking_confirmed": bool, "confidence": float, "summary": "简短中文语义说明"}\n'
            "注意：如果桌上有手机但用户正专注写代码/看书，phone_present=true 且 is_distracted=false。"
            "喝水核验时，空手挥动或仅摸杯子必须返回 drinking_confirmed=false。\n"
            f"场景提示: {scene_hint}\n"
            f"当前状态: {json.dumps(context or {}, ensure_ascii=False)}"
        )
        payload = {
            "model": self.config.v_model,
            "messages": [{"role": "user", "content": self._build_image_content(prompt, image_b64)}],
            "temperature": 0.1,
            "max_tokens": 300,
        }
        try:
            resp = self._post_json("/chat/completions", payload)
            content = resp["choices"][0]["message"]["content"]
            result = self._extract_json(content)
            result["model"] = self.config.v_model
            result["mock"] = False
            return result
        except (urllib.error.URLError, KeyError, ValueError, json.JSONDecodeError) as exc:
            fallback = self._mock_analyze_scene(scene_hint, context or {})
            fallback["fallback_error"] = str(exc)
            return fallback

    def _mock_analyze_scene(self, scene_hint: str, context: dict[str, Any]) -> dict[str, Any]:
        hint = scene_hint.lower()
        if hint == "phone_on_desk_studying":
            return {
                "activity": "focus",
                "phone_present": True,
                "is_distracted": False,
                "posture_ok": True,
                "drinking_confirmed": False,
                "confidence": 0.94,
                "summary": "桌面可见手机，但用户正专注写代码/看书，语义判定为正常专注（避免传统目标检测误报）。",
                "model": self.config.v_model,
                "mock": True,
            }
        if hint == "phone_scrolling":
            return {
                "activity": "phone",
                "phone_present": True,
                "is_distracted": True,
                "posture_ok": False,
                "drinking_confirmed": False,
                "confidence": 0.96,
                "summary": "用户正在低头持续刷手机，语义判定偏离当前专注任务。",
                "model": self.config.v_model,
                "mock": True,
            }
        if hint == "posture_slouch":
            return {
                "activity": "slouch",
                "phone_present": False,
                "is_distracted": False,
                "posture_ok": False,
                "drinking_confirmed": False,
                "confidence": 0.93,
                "summary": "检测到持续低头弯腰驼背，颈椎前倾明显。",
                "model": self.config.v_model,
                "mock": True,
            }
        if hint == "cup_drinking":
            return {
                "activity": "drinking",
                "phone_present": False,
                "is_distracted": False,
                "posture_ok": True,
                "drinking_confirmed": True,
                "confidence": 0.95,
                "summary": "已语义确认用户端起水杯完成真实饮水动作。",
                "model": self.config.v_model,
                "mock": True,
            }
        if hint == "empty_hand":
            return {
                "activity": "idle",
                "phone_present": False,
                "is_distracted": False,
                "posture_ok": True,
                "drinking_confirmed": False,
                "confidence": 0.89,
                "summary": "仅检测到空手挥动/未饮水，未通过喝水核验。",
                "model": self.config.v_model,
                "mock": True,
            }
        return {
            "activity": "focus",
            "phone_present": False,
            "is_distracted": False,
            "posture_ok": True,
            "drinking_confirmed": False,
            "confidence": 0.92,
            "summary": f"语义判断当前保持专注中（mode={context.get('mode', 'FOCUS')}）。",
            "model": self.config.v_model,
            "mock": True,
        }

    def parse_sticky_note(self, image_b64: str | None) -> dict[str, Any]:
        """MiniCPM-OCR: Extract structured todos from a handwritten sticky note."""
        if self.config.mock_mode:
            return {
                "raw_markdown": "- 完成松果 CAM 复看证据整理\n- 联调 MiniCPM-V 语义判别与喝水核验\n- 录制 90 秒单机实拍演示视频",
                "todos": [
                    "完成松果 CAM 复看证据整理",
                    "联调 MiniCPM-V 语义判别与喝水核验",
                    "录制 90 秒单机实拍演示视频",
                ],
                "model": self.config.ocr_model,
                "mock": True,
            }

        prompt = (
            "请识别图片中的手写便利贴或纸质待办文字，输出严格 JSON：\n"
            '{"raw_markdown": "原文markdown", "todos": ["待办1", "待办2"]}'
        )
        payload = {
            "model": self.config.ocr_model,
            "messages": [{"role": "user", "content": self._build_image_content(prompt, image_b64)}],
            "temperature": 0.0,
            "max_tokens": 500,
        }
        try:
            resp = self._post_json("/chat/completions", payload)
            content = resp["choices"][0]["message"]["content"]
            result = self._extract_json(content)
            if not isinstance(result.get("todos"), list):
                result["todos"] = []
            result["model"] = self.config.ocr_model
            result["mock"] = False
            return result
        except (urllib.error.URLError, KeyError, ValueError, json.JSONDecodeError) as exc:
            return {
                "raw_markdown": "- 识别失败，已回退示例待办",
                "todos": ["整理桌面便利贴内容"],
                "model": self.config.ocr_model,
                "mock": True,
                "fallback_error": str(exc),
            }

    def decide_agent_actions(
        self,
        state_snapshot: dict[str, Any],
        observation: dict[str, Any],
        tools: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """MiniCPM5-15B-A2.5B: Produce ordered single-board CPM Harness tool calls."""
        if self.config.mock_mode:
            return self._mock_decide_actions(state_snapshot, observation)

        system_prompt = (
            "你是运行在松果 CAM 单机上的 DeskMate Agent 大脑。"
            "根据 MiniCPM-V/OCR 的语义观察结果，规划调用 4 个板载工具："
            "set_pet_expression, speak_voice, log_hydration, add_sticky_todo。"
            "保持语气符合当前 persona。"
        )
        payload = {
            "model": self.config.llm_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": json.dumps(
                        {"state": state_snapshot, "observation": observation},
                        ensure_ascii=False,
                    ),
                },
            ],
            "tools": tools,
            "tool_choice": "auto",
            "temperature": 0.2,
        }
        try:
            resp = self._post_json("/chat/completions", payload)
            msg = resp["choices"][0]["message"]
            tool_calls = msg.get("tool_calls") or []
            parsed: list[dict[str, Any]] = []
            for tc in tool_calls:
                fn = tc.get("function", {})
                args_raw = fn.get("arguments", "{}")
                args = json.loads(args_raw) if isinstance(args_raw, str) else args_raw
                parsed.append({"name": fn.get("name", ""), "arguments": args})
            if parsed:
                return parsed
        except (urllib.error.URLError, KeyError, ValueError, json.JSONDecodeError):
            pass
        return self._mock_decide_actions(state_snapshot, observation)

    def _mock_decide_actions(
        self,
        state_snapshot: dict[str, Any],
        observation: dict[str, Any],
    ) -> list[dict[str, Any]]:
        persona = state_snapshot.get("persona", self.config.persona)
        muted = bool(state_snapshot.get("muted", False))
        obs_type = observation.get("type", "vision")
        actions: list[dict[str, Any]] = []

        if obs_type == "ocr":
            todos = observation.get("todos", [])
            for item in todos:
                actions.append({"name": "add_sticky_todo", "arguments": {"content": item, "source": "ocr"}})
            actions.append({"name": "set_pet_expression", "arguments": {"expression": "ocr", "status_text": "便利贴已录入"}})
            if not muted:
                actions.append(
                    {
                        "name": "speak_voice",
                        "arguments": {
                            "text": get_persona_line(persona, "ocr_done", count=len(todos)),
                            "persona": persona,
                        },
                    }
                )
            return actions

        if observation.get("drinking_confirmed"):
            actions.append({"name": "log_hydration", "arguments": {"note": "MiniCPM-V 语义确认真喝水"}})
            actions.append({"name": "set_pet_expression", "arguments": {"expression": "happy", "status_text": "喝水打卡成功"}})
            if not muted:
                actions.append(
                    {
                        "name": "speak_voice",
                        "arguments": {"text": get_persona_line(persona, "hydration_done"), "persona": persona},
                    }
                )
            return actions

        if state_snapshot.get("mode") == "HYDRATION_CHECK" and not observation.get("drinking_confirmed"):
            actions.append({"name": "set_pet_expression", "arguments": {"expression": "thirsty", "status_text": "未确认真喝水动作"}})
            if not muted:
                actions.append(
                    {
                        "name": "speak_voice",
                        "arguments": {"text": get_persona_line(persona, "hydration_miss"), "persona": persona},
                    }
                )
            return actions

        activity = observation.get("activity", "focus")
        if activity == "phone" and observation.get("is_distracted"):
            actions.append({"name": "set_pet_expression", "arguments": {"expression": "angry", "status_text": "抓包：持续刷手机"}})
            if not muted:
                actions.append(
                    {
                        "name": "speak_voice",
                        "arguments": {"text": get_persona_line(persona, "phone"), "persona": persona},
                    }
                )
            return actions

        if activity == "slouch" and not observation.get("posture_ok"):
            actions.append({"name": "set_pet_expression", "arguments": {"expression": "staring", "status_text": "提醒：请挺直腰背"}})
            if not muted:
                actions.append(
                    {
                        "name": "speak_voice",
                        "arguments": {"text": get_persona_line(persona, "slouch"), "persona": persona},
                    }
                )
            return actions

        if observation.get("phone_present") and not observation.get("is_distracted"):
            actions.append(
                {
                    "name": "set_pet_expression",
                    "arguments": {"expression": "focus", "status_text": "语义免误报：桌上有手机但正专注"},
                }
            )
            return actions

        actions.append({"name": "set_pet_expression", "arguments": {"expression": "focus", "status_text": "保持专注中"}})
        return actions

    def synthesize_voice(self, text: str, persona: str) -> dict[str, Any]:
        """VoxCPM2 TTS cue (falls back to browser Web Speech API in mock/offline mode)."""
        voice_map = {
            "strict": "deskmate_strict_cn",
            "gentle": "deskmate_gentle_cn",
            "dialect": "deskmate_sichuan_cn",
        }
        voice_id = voice_map.get(persona, "deskmate_sichuan_cn")
        if self.config.mock_mode:
            return {
                "model": self.config.vox_model,
                "voice": voice_id,
                "persona": persona,
                "text": text,
                "audio_b64": None,
                "engine": "web_speech_fallback",
                "mock": True,
            }
        url = f"{self.config.base_url}/audio/speech"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.config.api_key}",
        }
        payload = {"model": self.config.vox_model, "voice": voice_id, "input": text, "response_format": "mp3"}
        try:
            req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=self.config.request_timeout) as resp:
                raw = resp.read()
            return {
                "model": self.config.vox_model,
                "voice": voice_id,
                "persona": persona,
                "text": text,
                "audio_b64": base64.b64encode(raw).decode("ascii"),
                "engine": "voxcpm2_api",
                "mock": False,
            }
        except Exception:
            return {
                "model": self.config.vox_model,
                "voice": voice_id,
                "persona": persona,
                "text": text,
                "audio_b64": None,
                "engine": "web_speech_fallback",
                "mock": True,
            }
