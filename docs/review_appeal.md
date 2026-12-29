# #751 / #819 复看补证回复文案（真实 ModelBest MAP API 全链路版）

```text
感谢老师专业细致的核验！针对上次指出的 5 项证据边界，我已完成代码升级并接入真实 ModelBest MAP API 跑通全部 5 个开放样本（无预设 scene_hint、无静默回退），现补交真实证据：

【一、新增可核验材料】
- 代码仓库（已更新至最新提交）：https://github.com/HowieYin/deskmate
- 真实 API 36s 演示视频（含实时遥测面板）：https://github.com/HowieYin/deskmate/blob/main/demo/deskmate_real_api_demo.mp4
- 脱敏真实 API 调用日志（JSONL）：https://github.com/HowieYin/deskmate/blob/main/demo/real_api_trace_sample.jsonl
- 11 项自动化单元测试全部通过（含 `test_real_mode_never_silently_falls_back_to_mock`、`test_open_camera_prompt_has_no_preset_hint`、`test_parse_ocr_markdown_todos`）。

【二、真实 MAP API 实测结果（全部 HTTP 200，mock=false）】
1. 连通性探测 `GET /v1/models`：310.3ms，返回 9 个可用模型（含 `MiniCPM-V-4.7-35B-A3B`、`minicpm-v-ocr-1.0`、`MiniCPM5-15B-A2.5B`、`VoxCPM2`）。
2. 写代码专注样本（无提示词）：`MiniCPM-V-4.7-35B-A3B` 1438.5ms 返回 `activity=focus, is_distracted=false, confidence=0.95`；`MiniCPM5-15B-A2.5B` 3547.5ms 决策保持专注状态。
3. 低头刷手机样本（无提示词）：`MiniCPM-V-4.7-35B-A3B` 1129.3ms 返回 `activity=phone, phone_present=true, is_distracted=true`；`MiniCPM5` 4060.0ms 触发分心提醒。
4. 喝水核验 + 空手挥动样本（无提示词）：`MiniCPM-V-4.7-35B-A3B` 1154.5ms 返回 `drinking_confirmed=false`，保持 `HYDRATION_CHECK` 不放行。
5. 真端杯喝水样本（无提示词）：`MiniCPM-V-4.7-35B-A3B` 1424.4ms 返回 `drinking_confirmed=true, confidence=0.98`；`MiniCPM5` 4577.2ms 调用 `log_hydration` 打卡解除提醒。
6. 中文便签 OCR 样本：`minicpm-v-ocr-1.0` 1587.1ms 返回 Markdown，`MiniCPM5` 8824.9ms 调用 3 次 `add_sticky_todo` 将 3 条中文待办全部入库（注：首次联调时因严格禁止静默回退，真实暴露了 `minicpm-v-ocr-1.0` 输出 Markdown 而非 JSON 的问题，已修复并完成复测）。

【三、证据边界透明说明】
- 本轮 5 张输入图片为离线测试样本（已放在仓库 `demo/samples/` 供复现），但所有 MiniCPM API 请求、原始返回 JSON、Tool Calling 和耗时均为 100% 真实 ModelBest MAP 平台响应；
- 真机物理触摸、板端扬声器、网络延迟与一镜到底实拍视频，将在收到松果 CAM 开发板后按「第 1 周单机 MVP → 第 2 周完整投稿」计划补齐交付。
```
