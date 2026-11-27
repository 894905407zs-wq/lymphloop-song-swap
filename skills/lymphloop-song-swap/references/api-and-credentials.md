# 接口与安全接入

每台设备单独隐藏输入官方Google Gemini、APIMART密钥；读取环境变量或系统凭据库，不写明文文件，不放聊天、命令参数、日志或分享包。已有本机凭据可读取复用，无需改动原技能。凭据存在不等于余额、权限与服务健康已确认。

```text
PYTHON scripts/credentials.py set gemini
PYTHON scripts/credentials.py set apimart
PYTHON scripts/credentials.py status all
```

原片检测**固定**官方Google Files API、`gemini-3.1-pro-preview`、温度0，由 `gemini_detect.py` 提交包内固定提示词、锚点与时间码视频。每段画面事实由 `analyze_video_gemini.py --stage reverse` 调用。v7 起音频不再调 Gemini：改词由 agent 看原片 ASR 写（`lyric_changes.py`）。两套接口各司其职；故障时只恢复同一请求，不自动切换通道。凭据输入统一使用 `credentials.py set`。

```text
PYTHON scripts/launch.py analyze_video_gemini.py CLIP.mp4 --stage reverse --product-form sachet --image PERSON.jpg --image SCENE.jpg --prompt-file REQUEST.txt --output RESULT.json --response-json --reuse-verified --allow-upload
```

通用Aiberm分析器的输入和图片内联合计上限14MiB；超限用完整时长压缩副本，不截去待分析内容。官方检测使用Files API上传时间码视频，不套用Aiberm内联限制。两者仅STOP/完整合法响应可复用，MAX_TOKENS/空响应不是完成。失败保留原响应，不重复运行全流程；结果未知时先核对，不能盲目重复付费提交。不要把“文档要求一次正确”说成能保证模型必然正确。

通用分析器只有 `--stage reverse`，须给当前片段的 `--prompt-file`。

视频生成**固定只走 100x 渠道**（`--channel x100` / `REPLACE_PRODUCT_GEN_CHANNEL=x100`，默认模型 **`100x-minimax-h3`**、线路 **`standard`**、分辨率 **`768P`**、画幅 `9:16`、`reference` 模式、4～15整数秒，由 `workflow.py generate` 队列提交；单段参考视频限制 ≤19 MB；**禁用外部 APIMART 视频生成**）。**只有 Suno 唱词嫁接走 APIMART** `https://api.apimart.ai/v1`，由 `suno_graft.py` 调用：`POST /uploads/audios?retention_days=3`（multipart file，≤15 MB，返回公网url）→ `POST /music/generations/uploadTask`（只传 audioFilePath）→ 每个改动窗口 `POST /music/generations/replaceMusic`（task_id、audio_index=1、start_s、end_s、prompt、infill_lyrics、tags、audio_format=wav），统一 `GET /music/tasks/{task_id}` 轮询；结果在 data.result.music[]，cost 字段为美元。整首重唱路径已删除。请求参数以脚本现有实现为准；变更模型或供应商必须明确说明。

`--allow-upload/--allow-submit` 只能在已有用户授权范围内使用。生成账本防止重复收费，中断用原输出目录恢复；POST状态不明先核对，不能以“网络重试”为由盲目再提交。新内容尝试每段最多4次，查询和重新下载不消耗生成尝试次数。服务级故障与内容不合格分开记录。
