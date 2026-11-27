---
name: lymphloop-song-swap
description: "视频换产品成片·时间码识别版（Antigravity 原生零 Gemini 版）：把英语或西语的竞品音乐剧广告换成 yesnap LymphLoop 成片。所有原依赖外部 Gemini 的步骤（时间码竞品识别、成分画面识别、单段画面事实提取、水印方向与标签判定）均由当前 Antigravity Agent 直接用 read_file 看视频/帧板与听音轨执行；非整数帧率或 VFR 原片在 init 时静默无损音轨转为严格 30fps CFR 后直接全量执行；每段原片去字幕作参考，agent 写五段式提示词，视频生成固定只走 100x 渠道 `100x-minimax-h3`（`standard` / `768P` / `9:16`）参考生成，禁用外部 APIMART 视频生成，有穿帮只重做那一个镜头；原曲不重唱，仅 Suno replaceMusic 走 APIMART 只把改动句嫁接回原曲；原时间轴回剪，生成段按原片字幕时间轴重画字幕，冲突字幕改词，漂浮水印盖 LYMPHLOOP。"
metadata:
  version: "7.5.0-antigravity"
---

## 本机运行入口（Antigravity 插件版）

本技能已迁移为独立的 Antigravity 插件（`$SKILL = $HOME/.gemini/config/plugins/lymphloop-song-swap/skills/lymphloop-song-swap`），运行脚本请直接调用本插件目录下的隔离 Python 环境与 `launch.py`（避免经 `skill-run` 误指向 `~/.codex/skills/`）：

- 运行方式：`"$SKILL/.venv/bin/python" "$SKILL/scripts/launch.py" SCRIPT.py 参数…`（例如 `production_orchestrator.py next --run RUN`）
- 首次使用：`.venv` 与 `.runtime` 不随仓库分发。若 `$SKILL/.venv` 不存在，先用本机 Python 3.10+ 运行 `python3 "$SKILL/scripts/bootstrap.py"` 建立隔离环境并下载依赖与 Whisper 模型，再按[环境与密钥](references/portable-setup.md)准备。Windows 的解释器在 `$SKILL/.venv/Scripts/python.exe`。
- 凭据加载：如需本机环境变量，先 `source ~/.config/apimart/env.zsh` 或走钥匙串凭据（不把密钥写进文件）。
- 100x 客户端：`scripts/x100.py` 已随包提供，它调用本机安装的 100x MCP 桥（默认 `~/.codex/plugin-sources/100x-mcp/plugins/100x`，可用 `X100_PLUGIN` 指到别处），需要 Node 和已登录的 100x 账号。

# 视频换产品成片 · 时间码识别版（Antigravity 原生零外部 Gemini 版）

一条流程：**原片 → 当前 Agent 找竞品与成分画面 → 换画面 → 改词嫁接回原曲 → 原时间轴回剪 → 看接缝 → 交付。**

**默认零外部 Gemini 模式**（`scripts/agent_native.py`，默认开启；仅显式设 `REPLACE_PRODUCT_ALLOW_EXTERNAL_GEMINI=1` 才回退外部 API）：本流程中所有原调用外部 Google Gemini API 的步骤均改为由 **当前 Antigravity Agent 自己用 `read_file` 直接看视频/帧板、听音频** 执行：
1. **时间码竞品识别**（`gemini_detect.py`）：先输出 1 秒/格烧码扫看帧板与 `timecoded.mp4` 路径，Agent 亲自看完后写候选 JSON 数组并用 `--import-candidates FILE.json` 写入带完整哈希绑定的标准回执。
2. **成分画面识别**（`ingredient_detect.py`）：Agent 直接看扫看帧板/视频列出非我方成分画面，用 `--import-findings FILE.json` 导入并自动比对我方 7 种成分。
3. **单段画面事实提取**（`analyze_video_gemini.py --stage reverse`）：用 `--prepare-native` 输出片段视频与参考图路径，Agent 用 `read_file` 直接看片后写出 `shots[]` 事实 JSON（`prompt_source: "agent_segment_facts"`），再用 `--import-facts FILE.json` 绑定缓存。
4. **漂浮水印方向与标签判定**（`watermark_brand.py` / `flash_screen.py`）：优先走模板方向；无模板时保存放大截图供 Agent 用 `read_file` 自查，绝不调用外部 Flash。

## 开始

1. 读 [执行入口](references/production-workflow.md) 和 [固定资产](references/fixed-assets.md)。每条原片一个独立 run；已有 run 先 `next`。**只按 `production-run.json` 决定下一步。** 一个窗口最多同时做 5 条，直到交付或明确阻塞。
2. 按顺序做，到哪步读哪份文档：

| 步骤 | 做什么 | 交给下一步 |
|---|---|---|
| 1. [识别](references/source-product-detection.md) | 烧码 → Agent 看 1 秒扫看帧板与烧码视频做竞品召回（`gemini_detect.py --import-candidates`）+ 成分画面识别（`ingredient_detect.py --import-findings`）→ 候选外扩局部复核、逐帧锁边 | 锁定的替换区间 |
| 2. [换画面](references/visual-replacement.md) | 按镜头切点拆子段 → 去字幕参考片 → Agent 直接用 `read_file` 看切片写画面事实（`analyze_video_gemini.py --stage reverse --import-facts`）→ 按[产品与动作](references/product-rules.md)出骨架写五段式 → Mini 生成 → 按原片切点对齐 → 看片与帧板只找穿帮 → 穿帮只重做那一镜 → `visual-review.json` → 渲染母版 | 视觉母版 |
| 3. [改词嫁接](references/audio-workflow.md) | 原片 medium 听写 → agent 写 changes.json → `lyric_changes.py build` → `suno_graft.py` plan/run/assemble | 原时间轴的嫁接音频 |
| 4. [回剪](references/hard-recut.md) | 母版沿用原时间轴，只剪删除段，混入嫁接音频，生成段按原片字幕时间轴重画字幕，冲突字幕改词，水印盖 LYMPHLOOP（无外部 Flash 调用） | 成片 |
| 5. [交付](references/production-workflow.md) | agent 看一遍所有接缝并听写改词句，写 `final-check-v3`，deliver | 最终 MP4 |

## 验收标准

- **非整数帧率 / VFR 原片自动规范化**：遇到任何非整数帧率（如 `29.97fps`、`23.976fps`）或 VFR 原片，**不再阻塞询问**——`production_orchestrator.py init` 会自动静默将其无损音轨（MP4 兼容音轨直接 `-c:a copy`，其余无损转 `alac`）转为严格 `30fps` CFR（`RUN/normalized-source-cfr30.mp4`），并一并全量执行后续全部 5 个阶段。
- **识别**：只用包内固定提示词和锚点图；手机商品页**整镜头重新生成**，不贴屏。故事里别的品牌的产品不换、唱词不改。替换区间对齐镜头切点。烧码副本只供检测，其余一律用无时间码原片。
- **产品形态和动作**按 [产品与动作](references/product-rules.md)：指尖捏细瓶换未开条包，整手握瓶、台面立瓶换 1 个纸盒；**画面里不撕条包**，服用只有闭唇含住已开条包轻抿；条包不自己立着；画面只有 1 个产品；纸盒按真实尺寸（盒≈手掌宽）、正面朝镜头；不写勺子、滴管、厘米数和"与原瓶大小一致"。纸盒镜头给九视图 + 手拿盒两张实拍；静态无手纸盒镜头可经用户批准只给九视图（`box_views_only`）。
- **生成**：**固定只走 100x 渠道**（`--channel x100`，默认模型 **`100x-minimax-h3`**、线路 **`standard`**、分辨率 **`768P`**、画幅 `9:16`、`reference` 模式；单段参考视频 ≤19 MB；**禁用外部 APIMART 视频生成，仅 Suno 唱词嫁接走 APIMART**），视频参考（本段原片去字幕作 @视频1，竞品不抹，只上传实拍产品图）；提示词完整五段式，agent 按 `prompt_skeleton.py` 骨架写，Gemini 只给事实。**每个有纸盒或条包的镜头写“大小参照：”**（用户 2026-11-25）：画面里有人脸先比人脸，再比离产品最近的实际物体（手的张开、杯子、手机），不拿竞品或要移除的东西比；提交前检查不过就拒（见 product-rules.md 2b）。4～15 整数秒。**每段一次付费生成**；有穿帮只把那一个镜头单独重生成再接回，同一处最多 3 次。生成画面道具上的旧品牌字用 `brand_text_fix.py` 改字，不贴图、不抹除。
- **只找穿帮**：比例明显失调、侧面当正面、竞品残留、手凭空出现、条包立着等。比例差不多、透视、小字乱码、嘴角流液都不算。修不掉的写进 `known_defects` 并告诉用户，不假装通过。
- **改词只改**品牌名、产品形态、使用方式、LymphLoop 没有的点名成分；赠送促销删掉、不换成别的优惠；lymphatic、功效、其他促销、草药数量不改。原语言不变，不翻译。
- **原曲不重唱**：Suno replaceMusic 只重唱改动句（prompt 与 infill_lyrics 都只写新词），整段混音拼回、不分轨。2 条候选都听写，挑改动词最全的；品牌名必须听得到；只有清楚唱了旧词才付费重提（首次 + 最多 3 次）；未改动的词漏唱不重做。
- **回剪**沿用原时间轴：不变速、不逐句硬匹配，只剪删除段。**生成段补字幕**：按原片同一时刻的字幕时间轴，用原样式重画到生成画面上，改词直接画新词（用户 11-21 要求、11-22 定做法）；保留的原片镜头**字幕只改冲突词**（用户 11-21 选 B）。**漂浮水印盖白色 LYMPHLOOP**（先用存好的 LYMPHORIA.CO 模板逐帧比对，不 OCR，约 20 秒；对不上才 OCR），原位置原大小原方向，瓶标不算水印。

## 成本、并行、失败

默认 **Antigravity 原生零外部 Gemini 模式**（无需 `GEMINI_API_KEY`，不向 Google 上传视频，识别、成分画面、画面事实、水印复核全部由当前 Agent 本地看听完成）；视频生成固定走 **100x**（`--channel x100`，默认 `100x-minimax-h3` `standard` `768P` `9:16`，不走外部 APIMART）；**仅 Suno 唱词嫁接走 APIMART**。非整数帧率/VFR 原片静默无损音轨转为严格 `30fps` CFR 后一并全量执行。见 [API与凭据](references/api-and-credentials.md)。首次上传与付费需用户授权，已授权范围不反复询问。

最多 5 条/窗口，每条独立推进、独立重试和交付，一条故障不阻塞其余。成功产物内容未变直接复用；远端已创建的任务只恢复查询/下载；POST 结果不明不能盲目重复付费。接口错误、余额、权限与模型不可用如实报告，不冒充内容不合格去重试。修改已完成的阶段用该条 `resume`，不重建其他视频的任务。
