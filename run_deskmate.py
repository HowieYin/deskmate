#!/usr/bin/env python3
"""DeskMate CLI entry point for Mac simulator and 松果 CAM hardware."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from deskmate.config import DeskMateConfig
from deskmate.core.state_machine import DeskMateEngine
from deskmate.core.storage import DeskMateStore
from deskmate.hal.pineacam_adapter import PineaCAMHardwareAdapter
from deskmate.hal.sim_adapter import SimHardwareAdapter
from deskmate.models.minicpm_client import MiniCPMClient
from deskmate.web.server import DeskMateWebServer


def main() -> int:
    parser = argparse.ArgumentParser(description="DeskMate 桌宠工位官 (MiniCPM 火种计划 S2)")
    parser.add_argument("--mode", choices=("sim", "pineacam"), default="sim", help="运行模式: sim (Mac模拟器) / pineacam (真机)")
    parser.add_argument("--host", default="127.0.0.1", help="Web 仿真台监听地址")
    parser.add_argument("--port", type=int, default=8765, help="Web 仿真台端口")
    parser.add_argument("--mock", action="store_true", help="强制使用本地 Mock 模型响应")
    parser.add_argument("--check-api", action="store_true", help="探测 GET /v1/models 检查真实 MAP API 连通性并退出")
    parser.add_argument("--db", default=None, help="SQLite 数据库路径")
    args = parser.parse_args()

    config = DeskMateConfig.from_env(force_mock=True if args.mock else None, db_path=args.db)
    client = MiniCPMClient(config)

    if args.check_api:
        result = client.list_models()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("ok") else 1

    store = DeskMateStore(config.db_path)
    hal = PineaCAMHardwareAdapter() if args.mode == "pineacam" else SimHardwareAdapter()
    engine = DeskMateEngine(config=config, store=store, client=client, hal=hal)

    if args.mode == "pineacam":
        print("[DeskMate] 松果 CAM 真机模式已启动（按 Ctrl+C 退出）")
        try:
            while True:
                time.sleep(1.0)
        except KeyboardInterrupt:
            return 0
        finally:
            store.close()

    server = DeskMateWebServer(engine=engine, host=args.host, port=args.port)
    mode_label = "MOCK 演示模式" if config.mock_mode else "REAL MAP API 模式（无静默回退）"
    print(f"[DeskMate] 验证台已启动: http://{args.host}:{server.actual_port} ({mode_label})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[DeskMate] 正在退出...")
    finally:
        server.shutdown()
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
