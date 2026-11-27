# 唯一执行入口

从当前技能根目录运行；PYTHON是本机可用Python 3.10+，下层脚本统一经launch使用私有环境。此入口指挥Agent，不在后台替Agent调用推理模型。

本版本只接受 `replace-product-timecode-production-run-v2` 新run。不导入、重写或迁移原v6.0.1或含字幕制作阶段的旧run；旧任务与产物保留，不自动重跑。不要调用其他技能目录下的脚本或借用其运行目录。

```text
PYTHON scripts/launch.py production_orchestrator.py init INPUT.mp4 --run RUN
PYTHON scripts/launch.py production_orchestrator.py next --run RUN
```

每条视频唯一顺序：visual_detection → visual → audio → hard_recut → final_audit → deliver。多条之间没有阶段屏障，允许一条做检测、另一条已在嫁接音频。所有生产脚本经launch调用；不得绕开阶段检查直接启动后续收费/制作步骤。
`next` 给出本步inputs、outputs、reference、command和after_completion。可执行command直接执行；语义步骤按reference完成，不能把null命令当作已完成。已有回执先绑定/校验，不重复生产；填写返回的receipt_template，不能复制示例的PASS当真实审核。

| 阶段 | 默认结果位置 |
|---|---|
| visual_detection | visual-detection/visual-detection-gate.json（检测程序自动产生） |
| visual | visual/visual-gate.json |
| audio | audio/audio-gate.json |
| hard_recut | recut/hard-recut-gate.json |
| final_audit | final-audit.json |

```text
PYTHON scripts/launch.py production_orchestrator.py bind --run RUN --stage STAGE --receipt RECEIPT.json
PYTHON scripts/launch.py production_orchestrator.py next --run RUN
```

未检测到竞品时，next指向prepare-passthrough，直接沿用原画面；不造空生成任务，仍完成音频嫁接与原时间轴回剪。各脚本自动生成的报告优先直接用，不人工再造同内容文件。

第一步按[时间码识别](source-product-detection.md)：`init` 遇到非整数帧率或 VFR 原片时自动静默无损音轨转为严格 `30fps` CFR（`RUN/normalized-source-cfr30.mp4`）并绑定后续全流程；制作时间码代理并核对映射 → 原生召回候选 → agent 候选局部复核 → 导出锁定区间。后续画面用无时间码原片；视频生成默认走 100x `100x-minimax-h3` `standard` `768P`（4～15整数秒向上适配，不走外部 APIMART）；嫁接音频仅 Suno 走 APIMART 并沿用原片时间轴，成片只减去整句删除的促销段。

## 恢复，只处理变化处

status/next是轻量查询，不每次重新读完整视频、全部历史文件或再次审核。完成某步时验证该步；正式交付时统一深核验一次。

```text
PYTHON scripts/launch.py production_orchestrator.py status --run RUN
PYTHON scripts/launch.py production_orchestrator.py resume --run RUN --stage hard_recut
PYTHON scripts/launch.py production_orchestrator.py resume --run RUN --stage hard_recut --receipt CORRECTED_RECEIPT.json
PYTHON scripts/launch.py production_orchestrator.py verify --run RUN
```

resume撤销指定步及下游的登记，将本任务旧回执保存在RUN/history，保留所有素材、提示词、缓存和付费账本；next给重渲染分配稳定的revision输出路径，不覆盖旧成片，也不再次绑定失效回执。按next模板的实际路径执行，不硬抄文档示例旧路径。语义未变且哈希一致的子镜头继续复用；不因某个坏镜头新建整条run。本版本run可用verify补缓存，不重新生成；其他技能的run不能这样导入。若仅文件时间戳变化，可verify确认字节与绑定仍一致；不要把触碰文件等同必须重新付费。

同一run不能换原片，源变了应另建run。新窗口的新批次仍遵循本技能同一路径，不是接力执行旧批次。内部进度用于当前任务防重复和局部恢复，不把打包进度/跨设备迁移列为用户必要步骤。

## 多条隔离，同一窗口完成

批量只是最多5个独立run，`batch_production_runner.py`只提供init/next/status，不代替Agent执行，也不建立全局阶段或任意argv/DAG。manifest使用 `video-production-batch-v2`，例如：

```json
{"schema_version":"video-production-batch-v2","items":[
  {"id":"V01","source":"input-1.mp4","run":"runs/V01"},
  {"id":"V02","source":"input-2.mp4","run":"runs/V02"}
]}
```

```text
PYTHON scripts/launch.py batch_production_runner.py init BATCH.json --batch-run BATCH_DIR
PYTHON scripts/launch.py batch_production_runner.py next BATCH.json --batch-run BATCH_DIR
```

路径相对manifest解析；每条run不能相同或互相嵌套，人物帧、提示词、回执和付费账本各归本条。初始化新源先做一次轻量媒体有效性检查，损坏输入单独报错；查询进度不反复探测媒体。批次状态只是各run的摘要，不是第二套执行状态。报告 `groups.ready/attention/delivered` 和 `continue_ids`；`partial_attention` 不意味着停止整批，继续所有可推进项。只有全部交付才是 `delivered`。

一条完成当前步骤后立即取自己的下一步，不等最慢视频。单条报错只隔离该条，保留已完成素材，继续健康项；没有合格替补的内容失败或真实接口阻塞如实报告，不能伪造回执。等待远端任务时可推进其他条，不能反复提交已有任务。

每条内部仍按next指示顺序；可并发不同run的API及同run当前阶段的镜头队列，不允许同一run多个执行者同时改状态。错误恢复只用本条resume/现有账本，不创建另一条流程。当前窗口持续处理所有可执行项，最后列出成片及逐条阻塞原因，不要求用户换窗口接力，也不把单条阻塞标为整批成功。

正式入口在上传/收费/渲染之前检查该run当前阶段，且拒绝一个制作命令混用不同run。产物写在本条run内；共享固定产品图不受影响。已有Suno任务查询/下载和已完成Mini任务的重下载不是新制作。

## 一次最终检查与交付

Agent 只看**成片的实际编辑接缝**：每个生成段的进出点、删除段剪切点，用本机 medium 听写一遍每处改词句，看品牌名是否唱出（agent 不能真听，写听写结果）。用回剪报告里的 `kept_frame_ranges` 把原片时间换算到成片时间。不全片重扫竞品、不重看所有生成帧。发现问题只回对应阶段修（画面回 visual、唱词回 audio 重提那个窗口、字幕/水印回 hard_recut）。

按 next 给的 `final-check-v3` 模板填写：

```json
{"schema_version":"final-check-v3","reviewer":"agent","status":"PASS","final_video_sha256":"…",
 "seams_checked":[209.03,215.27,468.5],"findings":[],"known_defects":["7:31 那句 LymphLoop 唱得含糊"]}
```

门禁核：绑定成片、`seams_checked` 非空、`findings` 为空。`known_defects` 原样带进交付记录，交付时告诉用户。

```text
PYTHON scripts/launch.py production_orchestrator.py bind --run RUN --stage final_audit --receipt RUN/final-audit.json
PYTHON scripts/launch.py production_orchestrator.py deliver --run RUN --output FINAL.mp4
```

deliver 复核各阶段绑定后交付成片 MP4。
