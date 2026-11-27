# 音频：agent 改词，只把改动句嫁接回原曲

画面做完后再做本步。**不重唱整首**：原歌曲整条保留，只把改动句用 Suno replaceMusic 在原曲上重唱，再把整段混音拼回原曲；窗口外与原曲逐样本一致，时长 = 原片 − 删除段。

用户要求（2026-11-21）：音频要求不高，**只要品牌名、产品形态、使用方式换过来就行**。所以本步不再有 Gemini 原音频分析、GPT 曲风复核、预检契约、成曲 ASR、Gemini 接缝听审——这些都删了。

## 1. 原片 ASR

```text
PYTHON scripts/launch.py lyric_changes.py transcribe SOURCE.mp4 --language en --output RUN/audio/source.words.json
PYTHON scripts/launch.py lyric_changes.py show --source-asr RUN/audio/source.words.json
```

用本机 faster-whisper **medium**（small/small.en 在唱歌音频上会幻听）。`show` 打印带编号的词，一行一个停顿段。

## 2. Agent 写 changes.json

只改这几类，其余一个字不动：

| 改什么 | 例 |
|---|---|
| 被推荐产品的品牌名 | Lymphoria → LymphLoop |
| 产品形态 | bottle / drops → box / stick pack |
| 使用方式 | half a dropper under your tongue → just sip one stick pack |
| LymphLoop 没有的点名成分 | Stillingia → Dandelion，prickly ash → burdock root（见 [产品与动作](product-rules.md) 第 4 节） |
| 买一/二/三送一等赠送促销 | 删掉这个短语；整句只有促销就 `deleted:true` |

不改：lymphatic、功效机制、其他促销（70% off、退款保证）、草药数量。**故事里别的产品**（例：女主以前买的、没效果的滴剂）写 `product_ref:"other_product"`，原样保留（画面同样不换）。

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

- `w` = 这句在 `show` 里的首尾词编号（含）；`lyric` = 实际唱的原词（把 ASR 听错的改对：still injure → Stillingia）。
- `style` 可选，作 Suno tags；不写就用"同一歌手、旋律、速度和编曲"。
- 句内有改有不改时整句写进来（Suno 要上下文），只换要换的词。

```text
PYTHON scripts/launch.py lyric_changes.py build --source-asr RUN/audio/source.words.json --changes RUN/audio/changes.json --output RUN/audio/lyrics-map.json
```

build 会拒绝：target 句改完还唱竞品词；原词唱了竞品品牌而改词里没有 LymphLoop；other_product 句被改了；词编号越界或重叠。它还列出**没写进 changes 却听到竞品词的句子**（`unlisted_competitor_words`）——逐条看：真唱了就补进 changes，是误报（例 "still in high school" ≈ Stillingia）就不管。

## 3. 嫁接

```text
PYTHON scripts/launch.py suno_graft.py plan --lyrics-map RUN/audio/lyrics-map.json --source-asr RUN/audio/source.words.json --source-media SOURCE.mp4 --fps FPS --output RUN/audio/graft/graft-plan.json
PYTHON scripts/launch.py suno_graft.py run --plan RUN/audio/graft/graft-plan.json --output-dir RUN/audio/graft --allow-submit
PYTHON scripts/launch.py suno_graft.py select ...   # 仅当 run 报 needs_listen
PYTHON scripts/launch.py suno_graft.py assemble --plan RUN/audio/graft/graft-plan.json --ledger RUN/audio/graft/graft-ledger.json --output RUN/audio/final-song.wav --report RUN/audio/graft/graft-report.json
```

- plan：每个改动句一个替换窗口（首词前 0.2 秒到末词后 0.3 秒，相隔 <1 秒的并成一个）；**prompt 与 infill_lyrics 都只写新词**（留旧词 Suno 会照唱旧词）。整句删除的促销不进 Suno，记为按帧对齐的本地删除段。
- run：原曲直传 APIMART → 一次 uploadTask → 每个窗口一次 replaceMusic（约 $0.045/次），多窗口并行。Suno 每次给 2 条，**两条都用本机 medium 听写**，挑改动词唱得最全的；品牌名必须听得到（"lymph flow / lymph lube" 不算）。只有清楚唱了旧词才付费重提（首次 + 最多 3 次）；听不清品牌名的停在 `needs_listen`，交 Gemini 听后 `select --basis "听到的内容"`，不付费重提。本地听写失败一律报错停下，绝不当作"没唱新词"去重提。POST 结果不明绝不自动重提。
- 未改动的词漏唱或含糊不算失败、不重提（用户 11-21 定）。
- assemble：用候选自带的前后上下文与原曲互相关对齐，在上下文里找最像的点做 0.12 秒等功率交叉淡化；**拼整段混音，不分轨**；音量按上下文匹配（±3 dB）。句内删促销的窗口会唱短：音频照短，同时记一段等长的 `window_shrink` 画面剪切，回剪时自动挪到窗口内的镜头切点上（例：整段去掉 "Buy 2 Get 1" 镜头）。
- 没有任何改动句时，plan 无窗口，assemble 直接输出原曲（仍登记 graft-report）。

## 4. 登记

`audio-gate-v5`（按 next 模板路径）：`source_asr`、`changes`、`lyrics_map`、`graft_report`、`final_audio`。门禁核：lyrics-map 由 lyric_changes.py 从这份 ASR 和 changes 生成；graft-report 绑定本 run 原片、lyrics-map 与 final-song；时长 = 原片 − 删除段；每个改动句都在某个窗口里；每个窗口品牌名听到了（`brand_heard`）或有 `select` 依据。实在唱不清又不想再付费的窗口，写进 `accepted_unclear_windows` 并在交付时告诉用户。
