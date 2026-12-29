# DeskMate 桌宠工位官（松果 CAM 单机版）

面向 **MiniCPM 火种计划 S2 · 智能硬件赛道（松果 CAM / PineaCAM）** 的零外设、单机闭环 AI 桌面伴侣。  
本仓库已按两轮审核意见完成升级：
- **MiniCPM 不可替代主链路**：`MiniCPM-V 4.7`、`MiniCPM-OCR`、`MiniCPM5-15B-A2.5B`、`VoxCPM2`；
- **零外设单机闭环**：仅依赖松果 CAM 本体（8MP 摄像头 + 2.4 寸 640×480 触摸屏 + 1W 扬声器）；
- **真实模式禁止静默回退 Mock**：配置 `MINICPM_API_KEY` 后，任何 API 失败都会在 UI 和 JSONL 日志中如实报错并记录 HTTP 状态与耗时，绝不伪造结果；
- **开放摄像头零提示词判别 + 连续帧采样**：支持 `scene_hint="open_camera"`（Prompt 不含任何预设场景标签），并支持每 3 秒自动采样实时摄像头画面。

## 真实 API 快速验证（推荐补证流程）

1. 前往 OpenBMB MAP 平台获取 API Key：[https://platform.modelbest.cn/](https://platform.modelbest.cn/)（新用户注册即有免费体验额度）。
2. 配置环境变量并先做一次连通性探测：
```bash
export MINICPM_API_KEY="your_map_api_key"
export MINICPM_BASE_URL="https://api.modelbest.cn/v1"
export MINICPM_V_MODEL="MiniCPM-V-4.7-35B-A3B"   # 也可选 MiniCPM-V-4.7-1B

# 探测 GET /v1/models（打印 HTTP 状态、耗时 ms 与可用模型列表）
python3 run_deskmate.py --check-api
```
3. 启动验证台：
```bash
python3 run_deskmate.py --port 8765
```
打开 `http://127.0.0.1:8765`，确认右上角显示 **REAL MAP API 模式（无静默回退）**。
- 开启 Mac 摄像头，依次实拍 5 个开放样本：**① 手机在桌但专注 → ② 刷手机 → ③ 空手挥动 → ④ 真喝水 → ⑤ 手写便签（OCR）**。
- 右侧「实时 API 遥测日志」会同步显示 **Model 名、HTTP 状态、耗时 ms、原始返回 JSON**，同时落盘到 `logs/real_api_trace.jsonl`。

## 无 Key 离线 UI 演示（MOCK）
```bash
python3 run_deskmate.py --port 8765 --mock
```
35 秒离线 UI 流程视频见 [demo/deskmate_prototype_demo.mp4](demo/deskmate_prototype_demo.mp4)（该视频为 Mock 模式演示，真实 API 实拍视频将在获取 MAP Key 后补充）。

## 为什么必须用 MiniCPM？（传统 CV 无法替代的 3 类任务）

| 场景 | 传统 YOLO / Pose 痛点 | DeskMate × MiniCPM 语义闭环 |
| :--- | :--- | :--- |
| **专注 vs 摸鱼判别** | 桌面上放着手机就误报分心 | **MiniCPM-V 4.7** 结合人物行为与桌面上下文区分「桌上有手机但在写代码（免误报）」vs「低头刷手机摸鱼（抓包提醒）」 |
| **防糊弄“真喝水”核验** | 仅检测水杯出现或靠近就误打卡 | **MiniCPM-V 4.7** 对持杯饮水动作做语义核验：空手挥动不放行，返回 `drinking_confirmed=true` 才解除提醒 |
| **手写便利贴转待办 & 决策** | 无法理解手写纸条与多轮状态 | **MiniCPM-OCR** 解析手写便利贴入库 SQLite；**MiniCPM5-15B-A2.5B** 通过 Tool Calling 驱动屏幕表情与 **VoxCPM2** 多人设语音 |

## 运行自动化测试
```bash
python3 -m unittest discover -s tests -v
```
