# DeskMate 桌宠工位官（松果 CAM 单机版）

面向 **MiniCPM 火种计划 S2 · 智能硬件赛道（松果 CAM / PineaCAM）** 的零外设、单机闭环 AI 桌面伴侣。

## 真实 ModelBest MAP API 全链路实测（零 `scene_hint`、零静默回退）

- **真实 API 36 秒演示视频**：[demo/deskmate_real_api_demo.mp4](demo/deskmate_real_api_demo.mp4)
- **脱敏真实调用日志（JSONL）**：[demo/real_api_trace_sample.jsonl](demo/real_api_trace_sample.jsonl)
- **5 个开放测试样本**：位于 `demo/samples/`（说明：为快速复现，输入图像为 2 张 AI 生成测试图 + 1 张公开写代码照片 + 1 张 AI 生成喝水图 + 1 张本地渲染中文便签图；**所有 MiniCPM API 请求、返回 JSON、Tool Calling 与耗时均为真实 ModelBest MAP 平台响应**，收到松果 CAM 后将补交真机一镜到底实拍视频。）

| 步骤 | 输入样本 | 真实模型 | HTTP / 耗时 | 真实输出摘要 |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `GET /v1/models` | MAP 平台探测 | `200` / **`310.3ms`** | 返回 9 个可用模型（含 `MiniCPM-V-4.7-35B-A3B`、`minicpm-v-ocr-1.0`、`MiniCPM5-15B-A2.5B`、`VoxCPM2`） |
| 2 | `01_phone_on_desk_studying.jpg` | `MiniCPM-V-4.7-35B-A3B` → `MiniCPM5-15B-A2.5B` | `200` / **`1438.5ms`** + `3547.5ms` | `activity="focus"`, `is_distracted=false`, `posture_ok=true`, `confidence=0.95` |
| 3 | `02_phone_scrolling.jpg` | `MiniCPM-V-4.7-35B-A3B` → `MiniCPM5-15B-A2.5B` | `200` / **`1129.3ms`** + `4060.0ms` | `activity="phone"`, `phone_present=true`, `is_distracted=true` → 抓包提醒 |
| 4 | `03_empty_hand.jpg`（喝水核验中） | `MiniCPM-V-4.7-35B-A3B` → `MiniCPM5-15B-A2.5B` | `200` / **`1154.5ms`** + `18747.4ms` | `drinking_confirmed=false`（空手挥动不放行，保持 `HYDRATION_CHECK`） |
| 5 | `04_cup_drinking.jpg`（喝水核验中） | `MiniCPM-V-4.7-35B-A3B` → `MiniCPM5-15B-A2.5B` | `200` / **`1424.4ms`** + `4577.2ms` | `drinking_confirmed=true`, `confidence=0.98` → `log_hydration` 打卡成功 |
| 6 | `05_handwritten_note.jpg` | `minicpm-v-ocr-1.0` → `MiniCPM5-15B-A2.5B` | `200` / **`1587.1ms`** + `8824.9ms` | 成功识别并由 Agent 调用 3 次 `add_sticky_todo` 入库全部 3 条中文待办 |

> 真实测试期间严格开启「无静默回退」：首次测试 `minicpm-v-ocr-1.0` 时暴露其默认返回 Markdown 而非 JSON，系统如实显示 `OCR 失败 (ERR) · 未静默回退`；随后已补充 `_parse_ocr_markdown_todos` 完成适配并通过复测。

## 真实 API 快速复现

```bash
export MINICPM_API_KEY="your_map_api_key"
export MINICPM_BASE_URL="https://api.modelbest.cn/v1"
export MINICPM_V_MODEL="MiniCPM-V-4.7-35B-A3B"
export MINICPM_OCR_MODEL="minicpm-v-ocr-1.0"

python3 run_deskmate.py --check-api   # 探测 GET /v1/models
python3 run_deskmate.py --port 8765   # 打开 http://127.0.0.1:8765
```

## 运行自动化测试
```bash
python3 -m unittest discover -s tests -v
```
