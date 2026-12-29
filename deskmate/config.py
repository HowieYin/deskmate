"""Configuration loader for single-board 松果 CAM DeskMate."""

from __future__ import annotations

import os
from dataclasses import dataclass

VALID_PERSONAS = ("strict", "gentle", "dialect")


def _parse_bool(value: str | None, default: bool) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


@dataclass
class DeskMateConfig:
    api_key: str = ""
    base_url: str = "https://api.modelbest.cn/v1"
    v_model: str = "MiniCPM-V-4.7-35B-A3B"
    ocr_model: str = "minicpm-v-ocr-1.0"
    llm_model: str = "MiniCPM5-15B-A2.5B"
    vox_model: str = "VoxCPM2"
    mock_mode: bool = True
    strict_real_mode: bool = True
    persona: str = "dialect"
    db_path: str = ""
    trace_log_path: str = ""
    request_timeout: int = 30

    @classmethod
    def from_env(cls, force_mock: bool | None = None, db_path: str | None = None) -> DeskMateConfig:
        api_key = os.getenv("MINICPM_API_KEY", "").strip()
        base_url = os.getenv("MINICPM_BASE_URL", "https://api.modelbest.cn/v1").strip().rstrip("/")
        persona = os.getenv("DESKMATE_PERSONA", "dialect").strip().lower()
        if persona not in VALID_PERSONAS:
            persona = "dialect"

        env_mock = os.getenv("DESKMATE_MOCK")
        if force_mock is True:
            mock_mode = True
        elif env_mock is not None and env_mock != "":
            mock_mode = _parse_bool(env_mock, default=True)
        else:
            mock_mode = not bool(api_key)

        repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        default_db = os.path.join(repo_root, "deskmate_data.sqlite3")
        default_trace = os.path.join(repo_root, "logs", "real_api_trace.jsonl")

        return cls(
            api_key=api_key,
            base_url=base_url,
            v_model=os.getenv("MINICPM_V_MODEL", "MiniCPM-V-4.7-35B-A3B").strip(),
            ocr_model=os.getenv("MINICPM_OCR_MODEL", "minicpm-v-ocr-1.0").strip(),
            llm_model=os.getenv("MINICPM5_MODEL", os.getenv("MINICPM_LLM_MODEL", "MiniCPM5-15B-A2.5B")).strip(),
            vox_model=os.getenv("VOXCPM_MODEL", "VoxCPM2").strip(),
            mock_mode=mock_mode,
            strict_real_mode=True,
            persona=persona,
            db_path=db_path or os.getenv("DESKMATE_DB_PATH", default_db).strip(),
            trace_log_path=os.getenv("DESKMATE_TRACE_LOG", default_trace).strip(),
            request_timeout=int(os.getenv("DESKMATE_TIMEOUT", "30")),
        )
