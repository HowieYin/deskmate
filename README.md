# DeskMate 桌宠工位官（松果 CAM 单机版）

面向 **MiniCPM 火种计划 S2 · 智能硬件赛道（松果 CAM / PineaCAM）** 的零外设、单机闭环 AI 桌面伴侣。  
本仓库已按审核意见完成收敛：**砍掉所有外置灯带/飞书联动等非核心外设**，并将 **MiniCPM-V 4.7 / MiniCPM-OCR / MiniCPM5-15B-A2.5B / VoxCPM2** 设为核心闭环中不可替代的语义判断主链路。

## 原型演示视频与截图
- **35 秒原型演示视频**：[demo/deskmate_prototype_demo.mp4](demo/deskmate_prototype_demo.mp4)
- **分步实拍界面截图**：位于 `demo/frames/`（依次覆盖：初始状态 → 桌上有手机但正写代码免误报 → 低头刷手机抓包 → 喝水核验 → 空手挥动不放行 → 真端杯喝水核验通过 → MiniCPM-OCR 扫便利贴入库）

## 为什么必须用 MiniCPM？（传统 CV 无法替代的 3 类任务）

| 场景 | 传统 YOLO / Pose 痛点 | DeskMate × MiniCPM 语义闭环 |
| :--- | :--- | :--- |
| **专注 vs 摸鱼判别** | 桌面上放着手机就误报分心 | **MiniCPM-V 4.7** 结合人物行为与桌面上下文区分「桌上有手机但在写代码（免误报）」vs「低头刷手机摸鱼（抓包提醒）」 |
| **防糊弄“真喝水”核验** | 仅检测水杯出现或靠近就误打卡 | **MiniCPM-V 4.7** 对持杯饮水动作做语义核验：空手挥动不放行，返回 `drinking_confirmed=true` 才解除提醒 |
| **手写便利贴转待办 & 决策** | 无法理解手写纸条与多轮状态 | **MiniCPM-OCR** 解析手写便利贴入库 SQLite；**MiniCPM5-15B-A2.5B** 通过 Tool Calling 驱动屏幕表情与 **VoxCPM2** 多人设语音 |

## 单机硬件范围（零外置硬件风险）
仅使用 **松果 CAM 本体**：
- **8MP 摄像头**：定时/变化采样桌面画面与便利贴
- **2.4 寸 640×480 IPS 触摸屏**：动态桌宠表情 + 底部 4 个触控按钮（专注/休息、喝水核验、扫便利贴、切人设）
- **1W 扬声器**：VoxCPM2 毒舌 / 温柔 / 川渝方言语音提醒

## 拿到板子后 1 周 / 2 周交付范围
- **第 1 周（最小可演示 MVP）**：开箱联网与 MAP API 联调，切换 `--mode pineacam` 迁移上板，跑通「摄像头采集 → MiniCPM-V 4.7 专注/摸鱼与真喝水核验 → 640×480 触摸屏表情 + VoxCPM2 语音」闭环。
- **第 2 周（完整交付与录制）**：接入 MiniCPM-OCR 手写便利贴拍录待办，优化界面与帧采样节流，整理复现文档并录制 90 秒一镜到底实拍视频投稿。

## 快速体验（Mac 640×480 仿真台 · 零依赖）
仅使用 Python 3.9 标准库，无需 `pip install`：

```bash
# 默认无 Key 自动进入 MOCK 演示模式
python3 run_deskmate.py --port 8765

# 接入真实 OpenBMB MAP API
export MINICPM_API_KEY="your_map_api_key"
export MINICPM_BASE_URL="https://api.modelbest.cn/v1"
python3 run_deskmate.py --port 8765
```

打开浏览器访问 `http://127.0.0.1:8765`，即可一键对比演示：
- 「桌上有手机但在写代码（免误报）」 vs 「低头刷手机摸鱼（抓包提醒）」
- 「空手挥动（核验不放行）」 vs 「真端杯喝水（核验通过打卡）」
- 「低头驼背（坐姿提醒）」 + 「拍手写便利贴（MiniCPM-OCR 转待办）」

## 运行自动化测试
```bash
python3 -m unittest discover -s tests -v
```

## 目录结构
- [demo/deskmate_prototype_demo.mp4](demo/deskmate_prototype_demo.mp4) — 35 秒原型演示视频
- [docs/architecture.md](docs/architecture.md) — 单机版 MiniCPM 核心主链路架构图
- [docs/review_appeal.md](docs/review_appeal.md) — 火种计划 #751/#819 复看证据摘要
- `deskmate/core/` — 状态机与 SQLite（语义指标 / 待办 / 调用日志）
- `deskmate/models/` — OpenAI 兼容 MiniCPM 全家桶客户端（真实 MAP API + 确定性 Mock）
- `deskmate/skills/` — CPM Harness 工具层（4 个单机工具）与 `SKILL.md`
- `deskmate/hal/` — `SimHardwareAdapter`（Mac 仿真）与 `PineaCAMHardwareAdapter`（MaixPy 真机）
- `deskmate/web/` — 640×480 松果 CAM 单机版 Web 仿真台
- `tests/` — 自动化单元测试
