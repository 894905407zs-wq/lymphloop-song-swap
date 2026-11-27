---
name: lymphloop-song-swap
description: "视频换产品成片·时间码识别版（Antigravity 原生零 Gemini 版）：把英语或西语的竞品音乐剧广告换成 yesnap LymphLoop 成片。所有视觉与音频识别/审片步骤均由当前 Antigravity Agent 直接用 read_file 看视频/帧板与听音轨执行（零外部 Gemini/Flash/Aiberm）；非整数帧率或 VFR 原片在 init 时静默无损音轨转为严格 30fps CFR 后一并全量执行；每段原片去字幕作参考，agent 写五段式提示词，视频生成固定只走 100x 渠道 `100x-minimax-h3`（`standard` / `768P` / `9:16`），禁用外部 APIMART 视频生成，有穿帮只重做那一个镜头；原曲不重唱，仅 Suno replaceMusic 走 APIMART 只把改动句嫁接回原曲；原时间轴回剪，生成段按原片字幕时间轴重画字幕，冲突字幕改词，漂浮水印盖 LYMPHLOOP。"
metadata:
  version: "7.6.0"
---

# LymphLoop Song Swap（音乐剧换品成片 · Antigravity 原生版）

全链路：**原片（非整数帧静默无损转 30fps CFR）→ 原生识别竞品与成分画面 → 100x MiniMax H3 换画面 → APIMART Suno 改词嫁接回原曲 → 原时间轴回剪（补字幕 + 改冲突字幕 + 水印盖 LYMPHLOOP）→ 看听接缝终审 → 交付。**

## 运行入口

- 插件根目录：`$SKILL = $HOME/.gemini/config/plugins/lymphloop-song-swap/skills/lymphloop-song-swap`
- 所有生产脚本统一通过隔离 Python 与 `launch.py` 调用：`"$SKILL/.venv/bin/python" "$SKILL/scripts/launch.py" SCRIPT.py 参数…`
- **默认零外部 Gemini / Flash / Aiberm 模式**（`scripts/agent_native.py` 默认开启）：所有原需外部多模态模型的步骤均由当前 Antigravity Agent 直接用 `read_file` 看视频/帧板与听音轨完成：
  1. **时间码竞品识别**（`gemini_detect.py`）：生成 1 秒/格烧码扫看帧板与 `timecoded.mp4`，Agent 亲自看完后写候选 JSON 并 `--import-candidates` 导入绑定。
  2. **成分画面识别**（`ingredient_detect.py`）：Agent 看帧板/原片列出非我方成分画面，用 `--import-findings` 导入并自动对照我方 7 种成分过滤。
  3. **单段画面事实提取**（`analyze_video_gemini.py --stage reverse`）：用 `--prepare-native` 输出片段与参考图路径，Agent 用 `read_file` 看片写出 `shots[]` 事实 JSON 后 `--import-facts` 绑定缓存。
  4. **漂浮水印复核与音频选优**：水印优先走模板比对，无模板时由 Agent 用 `read_file` 查看放大图；音频选优与终审由 Agent 直接 `read_file` 听 WAV/MP4 并配合本机 Whisper `medium` 双重核验。

## 执行步骤

1. 先读 [执行入口](references/production-workflow.md) 和 [固定资产](references/fixed-assets.md)。每条原片一个独立 run；已有 run 先查 `next`，**只按 `production-run.json` 决定下一步**。
2. 按固定顺序推进，到哪步读哪份文档：

| 步骤 | 做什么 | 交给下一步 |
|---|---|---|
| 1. [识别](references/source-product-detection.md) | `init`（非整数帧/VFR 静默无损转 30fps CFR）→ 烧码 → Agent 看 1 秒扫看帧板与烧码视频做竞品召回（`--import-candidates`）+ 成分识别（`--import-findings`）→ 局部外扩复核、逐帧锁边 | 锁定的替换区间 |
| 2. [换画面](references/visual-replacement.md) | 按切镜拆子段 → 去字幕参考片（≤19 MB）→ Agent 用 `read_file` 看片写画面事实（`--import-facts`）→ 按 [产品与动作](references/product-rules.md) 出骨架写五段式 → 100x `100x-minimax-h3`（`standard`/`768P`）生成 → 切点对齐 → 看帧板/成片只找穿帮 → 穿帮只重做那一镜 → `visual-review.json` → 渲染母版 | 视觉母版 |
| 3. [改词嫁接](references/audio-workflow.md) | 原片 `medium` 听写 → agent 写 `changes.json` → `lyric_changes.py build` → `suno_graft.py` plan/run/assemble（>8 分钟长片确认无违规词后切 `<8min` 无损段上传再回拼全长母带） | 原时间轴嫁接音频 |
| 4. [回剪](references/hard-recut.md) | 母版沿用原时间轴，只剪删除段，混入嫁接音频，生成段按原片字幕时间轴重画字幕，保留镜头冲突字幕改词，漂浮水印盖 `LYMPHLOOP` | 成片 |
| 5. [交付](references/production-workflow.md) | Agent 直接看听全部编辑接缝与改词句（配合 `medium` 听写核验），写 `final-check-v3`，`deliver` | 最终 MP4 |

## 核心验收标准

- **非整数帧率 / VFR 自动规范化**：遇到 `29.97fps`、`23.976fps` 或 VFR 原片不再阻塞询问——`production_orchestrator.py init` 自动静默以无损音轨（`-c:a copy` / 无损 `alac`）转为严格 `30fps` CFR（`RUN/normalized-source-cfr30.mp4`）后一并全量执行。
- **识别**：只用包内固定锚点图与规则；手机商品页**整镜头重新生成**，不贴屏；故事里别品牌产品不换、唱词不改；替换区间对齐镜头切点；烧码副本只供检测，其余一律用无时间码原片。
- **产品形态与动作**：严格按 [产品与动作](references/product-rules.md)（指尖捏细瓶换未开条包，整手握瓶/台面立瓶换 1 个纸盒；**画面里不撕条包**；服用只有闭唇含住已开条包轻抿；条包不自立；画面只有 1 个产品；纸盒正面朝镜头；不写勺子/滴管/厘米数/"与原瓶大小一致"）。纸盒给九视图 + 手拿盒两张实拍；静态无手纸盒可按批准只给九视图（`box_views_only`）。
- **视频生成**：**固定只走 100x 渠道**（`--channel x100`，默认 **`100x-minimax-h3`** / **`standard`** / **`768P`** / `9:16` / `reference` 模式；单段参考视频 ≤19 MB；4～15 整数秒；**禁用外部 APIMART 视频生成**）。参考视频保留竞品不抹，只上传实拍产品图；五段式必须按 `prompt_skeleton.py` 骨架写完整，**每个有纸盒或条包的镜头必写「大小参照：」**（先比人脸再比最近实际物件，禁止拿竞品做参照）。每段一次付费生成；穿帮只重做那一镜再接回，同一处最多 3 次；道具旧品牌字用 `brand_text_fix.py` 改字。
- **只找穿帮**：只拦明显比例失调、侧面当正面、竞品残留、手凭空出现、条包立着、画面撕包/张嘴滴等硬伤；比例差不多、透视、小字乱码、嘴角流液不算瑕疵。修不掉的如实记进 `known_defects`。
- **改词与 Suno 嫁接**：只改品牌名、产品形态、使用方式、LymphLoop 没有的点名成分；赠送促销直接删掉不换优惠；`lymphatic`、功效、常规促销、草药数量不改；保持原语言不翻译。**只有 Suno 唱词嫁接走 APIMART**，只重唱改动句（prompt 与 infill_lyrics 只写新词），整段混音拼回不分轨；2 条候选都听写并用 `read_file` 核听选优，品牌名必须听得到；仅清楚唱旧词时重提（首次 + 最多 3 次），未改动词含糊不重提。
- **回剪与字幕水印**：原时间轴只剪删除段不变速；生成段按原片时间轴重画字幕（改词画新词）；保留镜头只改冲突词；漂浮水印优先模板比对盖白色 `LYMPHLOOP`，瓶标不算水印。

## 并行、复用与故障原则

- **服务分工**：视觉/音频分析与审片 = 当前 Antigravity 原生看听（零外部 Gemini/Flash/Aiberm）；视频生成 = **仅 100x**；唱词嫁接 = **仅 APIMART Suno**。见 [API与凭据](references/api-and-credentials.md)。首次上传与付费需用户授权，已授权范围不反复询问。
- **并发隔离**：按本机 CPU 预算并发独立推进（为系统预留约 4 核，例如 18 核机器上限 14 核、每个 worker 限 2 线程），每条独立推进、独立重试与交付，单条异常不阻塞其余。
- **幂等与诚实汇报**：成功产物未变直接复用；远端已建任务只恢复查询/下载；POST 结果不明严禁盲目重复付费；接口错误、余额与权限问题如实报告；修改已完成阶段用该条 `resume`，不重建其他视频任务。
