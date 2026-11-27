# 第四步：原时间轴回剪、补字幕、改冲突字幕与盖水印

嫁接后的歌曲保持原片时间轴，**不逐句硬匹配、不变速**。视觉母版原样保留，仅剪除 `graft-report.json` 中帧对齐的删除段并混入嫁接音频，在同一遍编码内完成生成段重画字幕、保留镜头冲突字幕改词与漂浮水印盖印：

```text
PYTHON scripts/launch.py render_graft_recut.py --visual-master RUN/visual-master.mp4 --audio RUN/audio/final-song.wav --graft-report RUN/audio/graft/graft-report.json --lyrics-map RUN/audio/lyrics-map.json --edit-plan RUN/edit-plan.json --watermark-scan RUN/watermark/scan.json --output RUN/recut/strict-recut.mp4 --report RUN/recut/strict-recut-report.json
```

## 1. 删除段处理
- 包含整句促销删除和变短窗口的 `window_shrink`；后者位置自动对齐到窗口内的镜头切点（报告 `video_cuts` 记 `snapped_to_shot_change`）。

## 2. 生成段补字幕（`caption_render.py`）
- 按原片同一时刻的字幕时间轴与样式（字号、高亮色块、白字柔影、卡拉 OK 逐词高亮），直接将新词重画到生成画面上。
- 复用换画面阶段 `evidence/S###.reference.work` 的 OCR 结果，自动对照当前唱词纠错、平滑 ≤10 帧空档/闪烁，保留英/西语重音字母并按本句改词表替换。

## 3. 保留镜头冲突字幕改词（`caption_fix.py`）
- 仅检查改词窗口时间内、未替换的保留原片镜头；字幕含被替换词时，**只用 LaMa 抹掉并重画该冲突词**，同行其余词保留原片像素与样式。
- 词表取 `lyrics-map.json` 的真实原词（`lyric_original`），中英/西语常用虚词与植物通用词不单独误改。

## 4. 漂浮水印盖白色 `LYMPHLOOP`（`watermark_stamp.py`）
- 在 visual 或 audio 阶段先扫一次水印：

```text
PYTHON scripts/launch.py watermark_stamp.py scan --source SOURCE.mp4 --output-dir RUN/watermark
```

- **模板优先（不 OCR）**：`assets/watermarks/lymphoria-fixed.json/.npz` 记录了 `LYMPHORIA.CO` 六处固定位置与笔画模板，逐帧比对仅需约 20 秒，只在真正有水印的帧原位置原方向盖白色不透明 `LYMPHLOOP`（瓶标不算水印）。
- **无模板兜底（零外部 Flash）**：若模板未命中，自动退回 OCR 扫描并保存放大截图，由当前 Agent 直接用 `read_file` 判定是否为漂浮水印与读向。若确认原片完全无漂浮水印，回剪时可省略 `--watermark-scan`。
- 渲染完成后自动核验 `watermark.verification.ok`（抽检盖字白色覆盖）。

## 5. 单遍编码与终审留意点
- 整条回剪只解码一次、编码一次（`libx264 -crf 12`），输出 `graft-recut-report-v1` 并核验 `总帧数 = 母版帧数 − 删除帧` 及音画时长一致。
- **终审重点排查两类常见字幕边角**：
  1. **保留镜头上的纯黄色卡拉 OK 高亮字幕**（如原片未替换镜头里高亮显示的 `Stillingia`）：`caption_fix.py` 以白色笔画定位，可能跳过纯黄字；终审若发现残词，对对应帧做无费用 LaMa 擦除并重跑回剪即可。
  2. **赠品删除切点后的字幕拖尾**（约 0.3–0.4 秒 / 10 帧，如 `llévate uno gratis` 拖进下一句）：终审若发现残余，清理对应 OCR 缓存后 `resume hard_recut` 重出。

最后按 `next` 模板登记 `hard-recut-gate-v2`（`strict_recut`、`strict_recut_report`）。
