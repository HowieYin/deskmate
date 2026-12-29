# DeskMate 单机版架构设计（MiniCPM 核心主链路）

## 1. 系统架构图

```mermaid
flowchart LR
    subgraph Board["松果 CAM 单机本体（零外设）"]
        CAM["8MP 摄像头\n定时/变化采样"] --> SM["DeskMateEngine\n单机状态机"]
        TOUCH["2.4寸 640x480 触摸屏\n4 个触控按钮"] --> SM
    end

    subgraph Models["OpenBMB MAP 平台（不可替代核心主链路）"]
        SM -->|"桌面行为帧"| VLM["MiniCPM-V 4.7\n语义判别：专注vs摸鱼 / 坐姿 / 真喝水"]
        SM -->|"便利贴照片"| OCR["MiniCPM-OCR\n手写待办结构化"]
        VLM --> LLM["MiniCPM5-15B-A2.5B\nTool Calling 动作规划"]
        OCR --> LLM
        LLM --> TTS["VoxCPM2\n毒舌 / 温柔 / 方言语音"]
    end

    subgraph Harness["CPM Harness（4 个板载工具）"]
        LLM --> UI["set_pet_expression\n(640x480 动态桌宠)"]
        LLM --> SPK["speak_voice\n(1W 扬声器 / WebSpeech)"]
        LLM --> HYD["log_hydration\n(真喝水打卡)"]
        LLM --> TODO["add_sticky_todo\n(SQLite 待办入库)"]
    end
```

## 2. 相比初版（#751）的关键收敛
1. **主次归位**：不再以 Pose/YOLO 作为主检测链路；核心语义判断（区分“桌上有手机但在写代码”与“刷手机摸鱼”、“真喝水核验”、“手写便利贴结构化”）全部由 MiniCPM 承担。
2. **零外设风险**：移除外置 PMOD RGB 灯带与飞书 Webhook 依赖，100% 围绕松果 CAM 单机（8MP 摄像头 + 2.4 寸触摸屏 + 1W 扬声器）构建闭环，确保 1~2 周内稳定交付。
3. **HAL 可直接迁移**：`SimHardwareAdapter`（Mac 仿真）与 `PineaCAMHardwareAdapter`（MaixPy 真机）共享同一接口，收到板子后仅需 `--mode pineacam` 启动并接入真实 `MINICPM_API_KEY`。
