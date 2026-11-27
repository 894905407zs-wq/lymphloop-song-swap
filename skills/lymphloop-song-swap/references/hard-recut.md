# 回剪：原时间轴 + 删除段 + 生成段补字幕 + 冲突字幕改词 + 水印盖 LYMPHLOOP

嫁接后的歌保持原片时间轴，**不逐句硬匹配、不变速**。视觉母版原样保留，只剪掉 graft-report 里按帧对齐的删除段，混入嫁接音频，同时给生成段补字幕、改冲突字幕、盖水印：

```text
PYTHON scripts/launch.py render_graft_recut.py --visual-master RUN/visual-master.mp4 --audio RUN/audio/final-song.wav --graft-report RUN/audio/graft/graft-report.json --lyrics-map RUN/audio/lyrics-map.json --edit-plan RUN/edit-plan.json --watermark-scan RUN/watermark/scan.json --output RUN/recut/strict-recut.mp4 --report RUN/recut/strict-recut-report.json
```

- **删除段**：整句促销删除和变短窗口的 `window_shrink`；后者只定长度，位置自动对齐窗口内的镜头切点（报告 `video_cuts` 记 `snapped_to_shot_change`）。
- **生成段补字幕**（用户 11-21 要求补；11-22 嫌复制像素"又慢效果又差"，选"按原片字幕时间轴重画"）：`caption_render.py` 读原片在每个生成段同一帧显示的字幕——哪几个词、几行、哪个词在高亮色块上——用同样的样式**重新画**到生成画面上。同一首歌、同一条时间轴，不平移。
  - 时间轴：直接用换画面阶段对这段原片跑过的 OCR（`evidence/S###.reference.work`），一般不用再 OCR；只认字幕带里、和这段唱词有共同词的行；单个 OCR 块逐个判断：白色细笔画、不是白底页面上的深色字（手机页 "Buy One"），和页面字粘在一起时只留色块上的那个词；同一行被拆开的块（色块上的词单独一块）按横向拼回一行。
  - 内容：每个词对照这一刻的唱词改正 OCR 误读（"DEdittle" → little、盒子印刷 "BUR" 丢掉），大小写随原字幕；被替换的词按这句改词表换，卡拉 OK 只显示了半句时按比例切新词（"Half a" → "Just sip"、"under your tongue" → "one stick pack"），两句里同样的旧词按各自那句换（3:49 与 7:42 的 "half a dropper"）。
  - 平滑：OCR 漏读不超过 10 帧的空档沿用前一条；两条相同字幕之间不超过 10 帧的不同读数算闪烁；逐词累加（"a" → "a little" → "a little bottle"）漏读前面淡出的词时，按随后出现的整行补回。
  - 样式：全片统一量一次——字号（按原字母高度，Avenir Next Bold，没有就用包内 Liberation Sans Bold）、高亮色（14,80,41 一类）、色块高度和左右留白；白字带柔和阴影，行尾正在唱的词画在圆角色块上。
  - 速度：2799042573824154 九段 45 秒（复制像素版 3–27 分钟）。报告 `caption_render` 记每段的字幕事件、样式。
  - 局限：白底页面上没有色块的白字（原片里本来也几乎看不见）不画；OCR 一帧都没读到的字幕画不出来。
- **冲突字幕**（用户 11-21 选 B）：字幕行含被替换的词时，**只抹掉并重画这个词**，同一行其余的词保留原片像素（11-21 整行重画把 OCR 误读画了出来：“DEdittle box”“BUR LymphLoop”，还丢了高亮色块、字变小、把上一行 “It's called” 一起抹掉）。在字幕行像素里按白色笔画分词；卡拉 OK 字幕正在唱的是行尾那个词，只有它可能在高亮色块上，色块宽度从它右侧量（背景的绿裙子会被当成色块）；不在唱词里的 OCR 词（盒子印刷 “BUR”）不算。新词用粗体无衬线（Avenir Next Bold，没有就用包内 Liberation Sans Bold），字高和基线照原词；原词在色块上就画同高的色块，多词替换时色块落在对应位置的词上（“Half a dropper” → “One Stick **Pack**”）；靠左、靠右或居中跟随左右邻词。大小写随原字幕。词表取 lyrics-map 的**真实原词**（`lyric_original`），不取 ASR 听写；常用短词（a、and、her…）不单独替换。只查改词窗口时间内、保留原片画面的镜头（生成段的字幕由 `caption_render` 直接按新词画）。

- **水印**：漂浮的 LYMPHORIA 水印在原位置、原大小、原方向盖白色不透明 LYMPHLOOP，每个固定位置整条片一个框，**只在有水印的帧盖**（不整条挂字）。扫描在 visual 或 audio 阶段先跑一次：

```text
PYTHON scripts/launch.py watermark_stamp.py scan --source SOURCE.mp4 --output-dir RUN/watermark
```

  **先用存好的模板，不 OCR**（2026-11-21 从 lymphloop-swap-claude 移植）：LYMPHORIA.CO 的片子水印都在同样 6 处（720×1280：四角竖排、偏中间两个横排，各约 26×130，15 条片子差 ≤ 3 px），`assets/watermarks/lymphoria-fixed.json/.npz` 存了位置、读向和每处的笔画模板。逐帧每处在 ±6 px 内做笔画比对：≥ 0.30 是水印，相邻 ≥ 0.20 的帧（淡入淡出）并进来，8 帧内空档补齐，两头各补 6 帧。8 分钟片约 20 秒（OCR 三遍约 25 分钟）。摘要 `method: template`，看 `scores` 每处的帧数即可。2799042573824154 对照：OCR 读到的帧 0 漏，多找出 OCR 漏读的一次右下角水印（7:56）；OCR 还把瓶标 LYMPHORIA 当成水印、0.8 秒补帧在没水印的帧上多盖了约 670 帧/处，模板都没有。
  比对不上（别的竞品或别的水印，终端会提示）自动退回 OCR 扫描，`--ocr-scan` 可强制：模糊匹配 LYMPHORIA 的误读、四边旋转放大补扫；Flash 逐个位置判断是水印还是瓶标/字幕（瓶标不算）；淡入淡出各补 0.8 秒。新竞品的水印也固定时，用几条 OCR 扫过的片子 `watermark_template.py build --film 视频 scan.json … --name 名 --target 词` 建模板，并登记进 `asset_registry.py` 的 CATALOG、重写清单。报告 `watermark.verification` 抽检盖字是否是白色。

**整条只解码一次、编码一次**（2026-11-22）：先准备好生成段要画的字幕、原片镜头要改的词、每个输出帧要盖的水印，再逐帧处理——画字幕、改词、跳过删除段、盖水印——直接送进同一个编码器，和嫁接音频一起出成片（libx264 crf 12）。之前是补字幕、改词、剪辑、盖水印各编码一遍，2799042573824154 整条回剪 5 分钟，合并后约 2 分钟，画质也少了三次重编码的损失。渲染器核验帧数 = 母版帧数 − 删除帧、音轨时长吻合，报告 `graft-recut-report-v1`。

登记 `hard-recut-gate-v2`（`strict_recut`、`strict_recut_report`）。门禁核：报告绑定母版、嫁接音频、graft-report 与成片；跑过生成段补字幕（`caption_render`，要 `--edit-plan`）和字幕改词（`caption_fix`）；run 里有水印扫描就必须盖过且抽检通过。
