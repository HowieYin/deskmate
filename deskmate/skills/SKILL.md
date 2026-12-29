---
name: deskmate-workstation-agent
description: DeskMate 桌宠工位官单机技能包（零外设），由 MiniCPM-V 4.7 / MiniCPM-OCR / MiniCPM5-15B-A2.5B / VoxCPM2 承担核心语义判断与主动反馈闭环。
version: 0.2.0
hardware: pineacam
---

# DeskMate CPM Harness Skill（松果 CAM 单机版）

面向松果 CAM（PineaCAM）内置的 **CPM Harness** 运行环境，仅依赖板载 **8MP 摄像头 + 2.4 寸 640×480 触摸屏 + 1W 扬声器**，封装 4 个核心 Agent 工具：

## 可用工具 (Tools)
- `set_pet_expression(expression, status_text)` — 驱动 2.4 寸 640×480 IPS 屏切换桌宠表情与提示文字。
- `speak_voice(text, persona)` — 调用 `VoxCPM2` 合成 `strict` / `gentle` / `dialect` 人设语音并播报。
- `log_hydration(note)` — 仅在 `MiniCPM-V 4.7` 确认真实端杯喝水动作（`drinking_confirmed=true`）后调用。
- `add_sticky_todo(content, source)` — 将 `MiniCPM-OCR` 解析出的手写便利贴待办写入本地 SQLite 清单。

## MiniCPM 不可替代的核心准则
1. **语义判别取代传统检测**：不把“桌上有手机”等同于“分心”，由 `MiniCPM-V 4.7` 结合人物行为上下文判断是专注学习/写代码还是持续刷手机。
2. **防糊弄喝水核验**：空手挥动或仅触碰杯子不放行，必须视觉语义确认真实饮水动作才解除提醒。
3. **单机闭环**：零外置灯带、零第三方硬件依赖，确保 1~2 周内稳定交付。
