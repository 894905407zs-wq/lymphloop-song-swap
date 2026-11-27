# 第一步：时间码原片产品识别

唯一顺序：原片烧码代理 → 官方Pro固定契约给候选 → agent 候选局部复核 → 帧级锁边并后延3帧 → 交给画面替换。使用本技能脚本和内置固定锚点、提示词；执行前读完[边界复核规则](boundary-review.md)。

## 1. 制作时间码代理与映射

按 `production_orchestrator.py next` 返回的当前run路径执行：

```text
PYTHON scripts/launch.py source_product_detection.py prepare INPUT.mp4 --run RUN/visual-detection
```

输出 `source-map.json`、`timecoded.mp4` 和原片首/中/末三处校验图。程序检查实际逐帧PTS、帧数和整数CFR，保留一一映射；这只是媒体映射校验，不是GPT全片视觉复审。GPT实际查看三处校验图，确认烧录时间码正确。对于任何非整数帧率（如 `29.97fps`、`23.976fps`）或 VFR 原片，`production_orchestrator.py init` 会在入队时自动静默以无损音轨（`-c:a copy` / 无损 `alac`）转为严格 `30fps` CFR（`RUN/normalized-source-cfr30.mp4`）并绑定为当前 run 的统一源片，后续全量阶段直接基于该严格 `30fps` CFR 源片执行，不再阻塞询问。

烧码代理仅给检测使用。之后反推、人物/场景截图、视觉母版与回剪都使用映射指向的无时间码原片。

## 2. 当前 Agent 原生召回候选（零外部 Gemini）

默认开启 Antigravity 原生模式，**不向外部 Google Gemini 上传视频**，直接由当前 Agent 看 1 秒扫看帧板与烧码视频完成召回：

```text
PYTHON scripts/launch.py gemini_detect.py RUN/visual-detection/timecoded.mp4 --source-map RUN/visual-detection/source-map.json --output-dir RUN/visual-detection/gemini
```

脚本会自动生成/定位 `RUN/visual-detection/sweep/` 的 1 秒/格带时间码扫看帧板，并打印 `anchor_image`（`assets/detection/lymphoria-anchor.png`）、`detection_prompt` 与 `timecoded_video` 路径。Agent 用 `read_file` 看锚点图、全部扫看帧板（对可疑区间直接 `read_file` 看 `timecoded.mp4`），写出候选 JSON 数组 `[{"start_time":"HH:MM:SS:FF","end_time":"HH:MM:SS:FF","type":"...","details":"..."}]` 到 `RUN/visual-detection/agent-candidates.json`，再导入并生成完整绑定回执：

```text
PYTHON scripts/launch.py gemini_detect.py RUN/visual-detection/timecoded.mp4 --source-map RUN/visual-detection/source-map.json --output-dir RUN/visual-detection/gemini --import-candidates RUN/visual-detection/agent-candidates.json
```

导入命令会按与原版完全相同的规则校验时间码、写入 `state.json` / `request.json` / `response.json` / `candidates.json` 并通过 `validate_cached_detection()` 门禁。

## 2b. 成分画面（当前 Agent 原生识别，必做）

Agent 对照扫看帧板与原片找出所有把“成分”当作画面元素展示的镜头（植物、花、叶、浆果、根、草药动画、成分字卡），写成 JSON 数组 `[{"start_time":"...","end_time":"...","ingredient":"...","visual":"...","caption_text":"..."}]` 后导入：

```text
PYTHON scripts/launch.py ingredient_detect.py --source-map RUN/visual-detection/source-map.json --output-dir RUN/visual-detection/ingredients --import-findings RUN/visual-detection/agent-ingredients.json
```

脚本自动对照 `assets/product-profile.json` 过滤掉我方 7 种成分，`to_review` 里是 LymphLoop 没有的成分。它们和瓶子候选一样逐帧锁边，写成新区间：`candidate_index:null`、`type:"成分画面"`、details 写成分名和要换成的我方成分。画面替换时用 `ingredient` 动作。

## 2c. 全片 1 秒扫看（必做）

候选窗口之外没人复查，故事里的第三方产品、成分画面、手机页、漂浮水印都会漏（2799042573824154 的问题全靠这一步发现）。

```text
PYTHON scripts/launch.py source_product_detection.py sweep --source-map RUN/visual-detection/source-map.json --output-dir RUN/visual-detection/sweep
```

约 10 张帧板（每格 1 秒、带时间码），agent 全部看完，在复核记录 `full_sweep` 里写 manifest 路径、哈希、`reviewed:true` 和 `findings`（看到了什么、怎么处理）。没有这一项 finalize 拒绝。故事里**别的品牌**的产品（主角以前买过、没效果的那种）不是要换的竞品：画面不换，对应唱词也不改（音频 `product_ref:"other_product"`）。

## 3. agent 局部核实与锁边

```text
PYTHON scripts/launch.py source_product_detection.py review --source-map RUN/visual-detection/source-map.json --candidates RUN/visual-detection/gemini/candidates.json --output-dir RUN/visual-detection/boundary-review --pad-seconds 5 --step-seconds 0.1
```

Gemini 的时间是约 1 秒抽帧估出来的（2799042573824154 的 10 个候选帧号全是 :14），不是抄的，误差约 ±1 秒，所以边界一律靠这一步。review 会在 `sheets/` 下按窗口出带时间码的帧板，看帧板，不用逐张打开单图。

每个候选起点检查 `[起点−5秒, 起点+1秒]`，终点检查 `[终点−1秒, 终点+5秒]`，不把每个长候选的整个中间段重复抽一遍。同一源帧共用缓存。按时间顺序真实看完窗口内图片；24/25fps的0.1秒位置取最近实际帧，不编造不存在的帧。

窗口最外侧仍有目标/疑点时，仅在该方向继续外扩3秒：

```text
PYTHON scripts/launch.py source_product_detection.py review --source-map MAP.json --candidates CANDIDATES.json --output-dir REVIEW_EXTENSION --extend-manifest PREVIOUS_REVIEW/review-manifest.json --extend-seconds 3 --edge before
```

`--edge` 可为before/after/both。继续到外侧明确干净。若多个窗口只有一个可疑，可用下面的 `--frame-range` 精确指定该局部，避免无关窗口重复扩展。

在粗判首/末可见帧附近按**真实每帧**查看：

```text
PYTHON scripts/launch.py source_product_detection.py review --source-map MAP.json --candidates CANDIDATES.json --output-dir REVIEW_FINE --step-frames 1 --frame-range FIRST LAST
```

FIRST/LAST为原片0起算帧编号，均包含在抽取范围；可重复传入多个frame-range。至少包含首/末可见帧及其前后相邻帧（片头/尾截断）。新发现的区间同样复核。全部证据归本条run，不能把“抽出来”填成“已看完”。

复制本条 `boundary-review/review-template.json` 为同目录的 `verified-review.json` 并据实际查看填写（使用next返回的确切路径）：

- 保留schema `timecoded-boundary-review-v1`、source_map/candidates哈希和reviewer。
- `review_manifests` 列出本次粗看、扩展和逐帧证据的路径与SHA256；`reviewed_window_ids` 为实际看完的窗口ID。
- `mapping_spot_checks_reviewed:true` 及 `outer_edges_clear:true` 只在真实核实后填写。
- reviewer 写 `local_gpt` 或 `local_claude`（实际看图的 agent）。
- 每个interval写 `candidate_index`（从1开始，新发现可null；Gemini 把一段连续画面拆成几个候选时写列表，如 `[3,4]`）、`first_visible_frame`、`last_visible_frame`、`type`、`details`。同候选可拆多个实际不连续区间。
- 误报索引写入 `dismissed_candidate_indices`；所有候选必须已确认或明确排除，不能遗忘。

## 4. 只后延一次，导出源区间

```text
PYTHON scripts/launch.py source_product_detection.py finalize --source-map MAP.json --candidates CANDIDATES.json --review RUN/visual-detection/boundary-review/verified-review.json --output-dir RUN/visual-detection
```

导出时区间自动对齐镜头切点：起点退到 3 秒内的上一个硬切，终点进到最后可见帧之后的第一个硬切（3 秒内），避免生成画面从镜头中间或叠化中间接进来；`shot_snap` 记录移动了多少帧，`start_on_cut/end_on_cut` 为 false 时说明附近没有硬切（软转场），审片留意。对齐后相接的段合并。

程序从未经扩展的最后可见帧L计算 `min(L+3, 实际末帧)`，重复执行不会再加3。输出：

- `verified-intervals.json`：人读HH:MM:SS:FF数组，end_time指包含的最后一帧。
- `detected-segments.json`：供下一阶段消费，start包含、end不包含，等于上述终帧+1；相接或重叠段合并。
- `visual-detection-gate.json`：证据绑定回执，按next指令绑定后进入visual。

这些是**原片需要替换的内容范围**，不是新音乐时间轴。生成时不足4秒向上到4秒、超过15秒先拆；原时间轴视觉母版完成后，再按新Suno唱词硬匹配已有画面。不要新增“源区间=生成时长=最终成片位置”的门禁。

若Gemini返回空数组，仍核对时间码三处图并完成空候选回执，然后按next走画面passthrough；不凭空生成镜头或追加另一套全片检测。取消最终复扫意味着候选窗口之外的整段漏报仍可能存在，不声称保证所有新片零遗漏。
