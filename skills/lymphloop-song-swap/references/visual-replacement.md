# 画面：一段证据、一段去字幕参考片、一份五段式提示词、看一次

输入是检测锁定的 `detected-segments.json`。先读 [产品动作](product-rules.md)。检测区间不可被后续模型任意缩短。

识别的原片区间负责指定必须换掉的内容，不直接指定最终成片的时间位置。只使用 `source-map.json` 对应的**无时间码原片**准备人物/场景图、反推和视觉母版。Mini请求长度向上取整到4～15秒；嫁接音频沿用原时间轴，生成段按原片切点对齐后放回原位置。

## 1. 拆镜头并一次准备证据

按真实切镜、人物/场景变化、主要动作拆分父区间，子段最长15秒；不足4秒仍保留原边界，生成4秒后裁取。子段写进 `atomic-segments.json`（每项 `id/parent_id/start/end`），按镜头切点拆，子段首尾相接正好覆盖父区间。

只运行一次：

```text
PYTHON scripts/launch.py workflow.py prepare-evidence-bundle INPUT.mp4 --segments ATOMIC_SEGMENTS.json --run RUN/evidence
```

产生本段切片、人物候选、独立逐秒审查帧及两个manifest；缓存内容未变直接复用。人物/场景图必须来自当前段，必要时用同父段或同视频相邻同人物同场景的干净帧、安全裁图。不得向Seedance传入带竞品的参考图，不生成首帧。

需要裁图或相邻同场景帧时，在反推前使用唯一登记命令，不手改清单：

```text
PYTHON scripts/launch.py workflow.py register-reference INPUT.mp4 --run RUN/evidence --segment-id S001 --role person --source-time 12.5 --crop 40 30 300 420
```

crop是原帧像素x/y/宽/高，可省略；场景图用role=scene；时间超出当前子段须加 `--same-scene-reason "同人物、服装、场景的干净相邻镜头"` 并真实看图确认。命令从同一原片实际取图、登记时间/裁切/哈希、刷新bundle，重复调用复用。选用它返回的路径。登记完成后再问 Gemini 事实、写提示词，不在已收费后悄悄变更参考。

## 2. 参考片：当前段原片去字幕（2026-11-21 起，与 lymphloop-swap-claude 统一）

每个替换子段把**本段无时间码原片**作为 @视频1 送模型，人物、服装、陈设、机位、镜头切换和手的运动都从它复刻；人物/场景截图只给 Gemini 和 agent 看，不再上传。

```text
PYTHON scripts/launch.py reference_video.py RUN/evidence/S001/clip.mp4 --duration N --lyrics-text "本段实际唱词（原片ASR）" --output RUN/evidence/S001.reference.mp4 --report RUN/evidence/S001.reference.json
```

- 只去字幕：LaMa 按整行抹掉和本段唱词同词的文字（瓶标、招牌不动）；**竞品原样保留，不抹**（抹出的糊块会被照搬，抹到脸会换人）。
- 末帧定住补到生成秒数 `N=max(4,ceil(源秒数))`，去掉音轨，≤50 MB。约 30 秒处理 1 秒片。
- 看一眼参考片帧板：字幕没了、没有糊块。报告 `status` 为 `captions_left` 时看残留帧，确认只是包装印刷就加 `--accept-leftovers "看到的内容"` 重跑；真是字幕就别提交。

## 3. Agent 看片提取事实并按骨架写五段式（零外部 Gemini）

默认开启 Antigravity 原生模式：**无需调用外部 Gemini**，由当前 Agent 直接用 `read_file` 看本段 `CLIP.mp4` 与证据单帧，提取每个镜头的客观事实（`shots[]`，含 `start`/`end`/`what_is_seen`/`competitor`，`prompt_source: "agent_segment_facts"`），再按 `prompt_skeleton.py` 骨架写出完整五段式提示词：

```text
PYTHON scripts/launch.py analyze_video_gemini.py CLIP.mp4 --stage reverse --product-form box_and_sachet --output RUN/prompts/S001-facts.json --prepare-native
# Agent 用 read_file 直接看 CLIP.mp4 与参考图，写出 S001-facts.raw.json 后导入并绑定缓存：
PYTHON scripts/launch.py analyze_video_gemini.py CLIP.mp4 --stage reverse --product-form box_and_sachet --output RUN/prompts/S001-facts.json --response-json --import-facts RUN/prompts/S001-facts.raw.json
PYTHON scripts/launch.py prompt_skeleton.py --product-form box_and_sachet --competitor "台面上那只棕色玻璃滴剂瓶、它的黑色胶头滴管和特写里滴落的液滴" --stage carton_standing --stage pull_from_carton --stage sealed_flat --output RUN/prompts/S001-skeleton.txt
```

- `--competitor`：本段看得见的每一处竞品，按外观写（颜色、材质、在哪、几个），不写竞品品牌名。
- `--stage`：一个镜头一个，按顺序。可选 `carton_standing`（台面立盒）、`carton_in_hand`（整手握盒两侧）、`sealed_in_fingers`（指尖捏未开条包）、`pull_from_carton`（从翻开的盒里竖直抽出条包）、`sealed_flat`（平躺的未开条包）、`sip_opened`（闭唇轻抿已开条包）、`opened_in_hand`、`squeeze_into_cup`、`lean_opened`、`hand_over_sealed`（递条包不离手）、`screen_page`、`ingredient`、`no_product`。对应关系见 product-rules 第 1 节。
- 填【写…】时：每阶段一句景别机位、一句产品动作（骨架给的不改）、一句其余动作、"结束时……"收尾；【事件脚本】只写正向；不写画幅、秒数、厘米、勺子、滴管、撕；静音生成不写台词音色；五段写完整，不为字数删段。

写完存提示词记录（schema 5 的 `gpt_review_file` 字段放它）：

```json
{"segment_id":"S001","review_source":"agent_prompt_record","status":"written","checks":{"source_frames_viewed":true,"product_rules_followed":true,"five_section_complete":true,"skeleton_product_parts_kept":true},"product_reference_assets":["…/carton-views.jpg","…/carton-hand-scale.jpg","…/sealed-packet-hand.jpg"],"final_seedance_prompt":"五段式全文（不含 # 注释行）"}
```

提交前程序核对：提示词和骨架的产品部分逐字一致、没有剩下的【写…】、产品图正好是该形态的实拍图且顺序与骨架一致、五段式检查全部通过。手机商品页段用 `screen_page` 形态和动作。

## 4. 提交 100x MiniMax H3、对齐、看一次

`generation-manifest.json` 用 **schema_version 5**，job 写 `prompt_source:"agent_five_section"`、`prompt_skeleton`（骨架路径）、`gemini_prompt_file`（事实文件）、`gpt_review_file`（agent 提示词记录），视频生成**固定走 100x 渠道**，默认 **`100x-minimax-h3` / `standard` / `768P`**、`9:16`、`reference` 模式（**禁止走外部 APIMART**；单段参考视频 ≤19 MB），带 `reference_video` 与 `reference_video_receipt`。提交前程序核对五段式和骨架；这一道保留，因为它挡在付费之前。

```text
PYTHON scripts/launch.py workflow.py generate RUN/generation-manifest.json --run RUN/generation --allow-submit --max-active 8
PYTHON scripts/launch.py align_shots.py CANDIDATE.mp4 --source SOURCE.mp4 --source-start START --source-end END --reference-receipt RUN/evidence/S001.reference.json --output RUN/qa/S001-aligned.mp4
PYTHON scripts/launch.py workflow.py prepare-frame-audit RUN/qa/S001-aligned.mp4 --run RUN/qa/audit/S001
```

**先按原片切点对齐**：Seedance 照参考片的镜头顺序生成，但不照镜头长短。镜头数相同时每一镜变速到原片那一镜的长度；镜头数不同时报告 `shot_count_differs`，就用原生成文件，`generated_end` = 时长 − 参考片补的定帧秒数。`check_shots` 列出变速超出 0.6–1.6 倍的镜头，看图时留意动作是否别扭。

Agent 看一遍帧板（0.5 秒一帧、16 帧一板），**只找穿帮**（[产品与动作](product-rules.md) 第 5 节）。微小包装文字漂移、比例差不多、透视都不算。

## 5. 有穿帮：只重做那一个镜头

每段默认一次付费生成。首生有穿帮时，**只把出问题的那个镜头单独重生成**（同一处最多 3 次，第 3 次不用再问），再接回首生：

- 用 `--source-start/--source-end` 截出那一镜，按 1–3 节同样出参考片、骨架和提示词，作为新 job（id 如 `S004-1-R1`）提交；改掉导致穿帮的那个因素（例：静态纸盒镜头被手部比例图引出一只手 → 只给九视图 `box_views_only`，这是用户逐镜批准的例外）。
- 接回：首生好的帧 + 重做镜头，用 ffmpeg 按帧拼成一个文件，再对齐。
- 生成画面里道具上印着旧品牌字（例：手机页页头照搬 LYMPHORIA）属于文字类问题，用 `brand_text_fix.py CLIP --old LYMPHORIA --new "Yesnap Health" --icon-left` 改字，不重做、不贴图。
- 3 次后仍有穿帮：如实写进 `known_defects`，告诉用户，不要假装通过。

## 6. 审片记录、编辑计划、母版

一个文件 `RUN/visual-review.json` 记下每段的结论（agent 写，不再分 visual-qa / coverage / atomic plan / frame-audit 多份）：

```json
{"schema_version":"visual-review-v1","items":[
 {"id":"S005-1","selected_sha256":"<edit-plan 里那个文件的 sha256>",
  "sheets_viewed":["qa/audit/S005-1/sheet-001.jpg"],
  "attempts":[{"task_id":"task_…","verdict":"rejected","reason":"静态纸盒镜头里伸进来一只手"},
              {"task_id":"task_…","verdict":"used"}],
  "goofs":[],"known_defects":["床上没有人，纸盒顶部略尖"]}]}
```

门禁只核：每个替换段都有一条、`selected_sha256` 等于编辑计划里的文件、列出的帧板确实存在、付费次数 1–4 且被弃的写了原因、`goofs` 为空。

编辑计划 `source_video/replacements`，每项 `id/source_start/source_end/generated_file/generated_start/generated_end`；所有替换项拼起来必须正好覆盖每个检测锁定区间（子段可以拆，不能漏、不能越界）。

```text
PYTHON scripts/launch.py workflow.py render RUN/edit-plan.json --output RUN/visual-master.mp4
```

visual 门禁回执 `visual-gate-v2`：`edit_plan`、`review`、`visual_master`、`visual_master_report`（按 `next` 给的模板路径）。
