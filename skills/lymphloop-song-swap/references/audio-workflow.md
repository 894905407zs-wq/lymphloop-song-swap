# 第三步：音频改词与局部嫁接（仅 Suno 走 APIMART）

画面母版完成后执行本步。**原曲不重唱**：整条原歌曲保留，仅用 APIMART Suno `replaceMusic` 重唱改动句并拼回原曲；窗口外与原曲逐样本一致，最终时长 = 原片 − 删除段。

## 1. 原片 ASR

```text
PYTHON scripts/launch.py lyric_changes.py transcribe SOURCE.mp4 --language en --output RUN/audio/source.words.json
PYTHON scripts/launch.py lyric_changes.py show --source-asr RUN/audio/source.words.json
```

西语源片传 `--language es`（原语言不变，绝不翻译）。固定使用本机 faster-whisper **`medium`** 模型（`small` 在唱歌音频上易幻听）。`show` 输出带词编号的停顿行。

## 2. Agent 写 `changes.json`

只改以下 5 类，其余一字不动：

| 改什么 | 示例 |
|---|---|
| 被推荐产品的品牌名 | `Lymphoria` → `LymphLoop` |
| 产品形态 | `bottle` / `drops` / `frasco` / `gotero` → `box` / `stick pack` / `caja` / `sobre` |
| 使用方式 | `half a dropper under your tongue` → `just sip one stick pack`；`medio gotero debajo de la lengua` → `un sobrecito directo a la boca` |
| LymphLoop 没有的点名成分 | `Stillingia` → `Dandelion` / `Diente de león`；`prickly ash` / `fresno espinoso` → `burdock root` / `raíz de bardana`（见 [产品与动作](product-rules.md) 第 4 节） |
| 买一/二/三送一等赠送促销 | 删掉该短语（不换别的优惠）；整句只有促销就标 `deleted: true` |

**不改**：`lymphatic` / `linfático`、功效机制、常规促销（如 70% off、退款保证）、草药数量。**故事里别品牌的产品**（主角以前买过、没效果的）标 `product_ref: "other_product"` 原样保留（画面同步不换）。

```json
{"competitor_brand":"Lymphoria",
 "competitor_words":["Stillingia","prickly ash","dropper","drops","bottle"],
 "style":"upbeat electronic pop, female lead vocal, rhythmic storytelling delivery",
 "changes":[
  {"id":"C3","w":[528,576],"lyric":"Then she pulled a little bottle out of her purse. … Lymphoria, no alcohol …",
   "revised":"Then she pulled a little box out of her purse. … LymphLoop, no alcohol …","product_ref":"target"},
  {"id":"C1","w":[329,340],"lyric":"a bottle of drainage drops from the health food store, nothing moved",
   "revised":"a bottle of drainage drops from the health food store, nothing moved","product_ref":"other_product"}]}
```

- `w` 为 `show` 中首尾词编号（含）；`lyric` 填实际唱的原词（修正 ASR 误听）；句内有改有不改时整句写进上下文。
- 改词尽量与原句音节数对齐，便于 Suno 贴合原旋律节拍。

```text
PYTHON scripts/launch.py lyric_changes.py build --source-asr RUN/audio/source.words.json --changes RUN/audio/changes.json --output RUN/audio/lyrics-map.json
```

`build` 会校验：target 句无竞品词残留、含竞品品牌句已换为 `LymphLoop`、`other_product` 未被改动、词编号不越界重叠，并列出 `unlisted_competitor_words` 供逐条核查补漏或排除误报。

## 3. Suno 局部嫁接（APIMART）

```text
PYTHON scripts/launch.py suno_graft.py plan --lyrics-map RUN/audio/lyrics-map.json --source-asr RUN/audio/source.words.json --source-media SOURCE.mp4 --fps FPS --output RUN/audio/graft/graft-plan.json
PYTHON scripts/launch.py suno_graft.py run --plan RUN/audio/graft/graft-plan.json --output-dir RUN/audio/graft --allow-submit
PYTHON scripts/launch.py suno_graft.py select ...   # 仅当 run 报 needs_listen
PYTHON scripts/launch.py suno_graft.py assemble --plan RUN/audio/graft/graft-plan.json --ledger RUN/audio/graft/graft-ledger.json --output RUN/audio/final-song.wav --report RUN/audio/graft/graft-report.json
```

- **plan**：每个改动句一个窗口（首词前 0.2s 到末词后 0.3s，间隔 <1s 合并）；**`prompt` 与 `infill_lyrics` 只写新词**。整句删除的促销不进 Suno，记为帧对齐本地删除段。
- **超 8 分钟长片规则**：APIMART Suno `uploadTask` 存在约 8 分钟（480 秒）单段时长上限（超长音频常返回泛化的 `content_policy_violation`）。遇到 >8 分钟原片时：先通查 `source.words.json` 确认改动区间无脏话/真违规词，再切出覆盖全部改动窗口的 `<480s` 无损 WAV 分段分别 `uploadTask` + `replaceMusic`，最后将所有通过窗口按原片时间轴样本级拼回完整全长母带（绝不借此绕过真实内容安全审查）。
- **run 与选优**：每个窗口 Suno 返回 2 条候选，两条均用本机 `medium` 听写并由当前 Agent 直接用 `read_file` 听音核验，挑改动词最全、品牌名清晰可辨的一条。仅在清楚唱出旧词时付费重提（首次 + 最多 3 次）；停在 `needs_listen` 时由 Agent 直接用 `read_file` 听两条候选后执行 `suno_graft.py select --basis "听到的内容"`，不付费盲重提。未改动词轻微含糊不算失败。
- **assemble**：用上下文互相关对齐做 0.12s 等功率交叉淡化，整段混音拼回不分轨，音量匹配 ±3 dB。句内删促销变短的窗口记录 `window_shrink`，回剪时自动对齐到镜头切点。无改动句时直接输出原曲并写 `graft-report.json`。

## 4. 登记

按 `next` 模板登记 `audio-gate-v5`（`source_asr`、`changes`、`lyrics_map`、`graft_report`、`final_audio`）。极个别实在唱不清又不愿继续付费的窗口可记入 `accepted_unclear_windows` 并如实告知用户。
