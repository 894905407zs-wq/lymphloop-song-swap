# 固定资产与用途隔离

所有固定参考都在当前技能的`assets/`中，完整目录由`assets/manifest.json`列出并逐个校验SHA256。不要寻找作者桌面、临时剪贴板目录、其他技能或旧任务的素材。先运行`asset_registry.py`验证；缺失或被改动时报告包损坏，不用相似图片静默顶替。

| 用途 | 内置资产 |
|---|---|
| 纸盒（两张一起给） | `product/carton-views.jpg`（同一纸盒白底九视图）+ `product/carton-hand-scale.jpg`（真手拿盒，只管比例和握法） |
| 未开条包 | `product/sealed-packet-hand.jpg`（手持密封条包实拍） |
| 已开条包 | `product/opened-packet-hand.jpg`（手持已开条包实拍） |
| 独立可见液体的颜色 | `lymphloop-liquid-color.jpg` |
| 成分图片证据 | `lymphloop-formula.webp`、盒背图 |
| 手机商品页重拍 | `lymphloop-product-detail-page.png` |
| 竞品识别与残留质检 | `competitors/lymphoria-bottle-source.jpg`、`competitors/lymphoria-dropper-source.jpg` |
| 官方原片检测唯一锚点 | `detection/lymphoria-anchor.png` |
| 官方原片检测固定提示词 | `detection/gemini-prompt.txt` |
| 漂浮水印模板（LYMPHORIA.CO 六处固定位置，扫描用，不进生成） | `watermarks/lymphoria-fixed.json` + `watermarks/lymphoria-fixed.npz` |
| 品牌、规格、成分、动作固定事实 | `product-profile.json` |
| 检测时间码及审计图字体 | `fonts/LiberationSans-Bold.ttf`，许可随附；不用于成片补字幕 |

官方原片检测使用从独立“原片产品识别”技能原样内置的PNG锚点与固定提示词，不替换、不追加手机页面/反射条款、不注入产品档案。两张竞品JPG只用于候选画面验收的辅助辨认。只识别容器、胶头、滴管与标签，忽略背景、手部和旧字幕，不把这些人物场景当作新片参考。所有竞品锚点严禁送Seedance生成；脚本按内容哈希拦截，改文件名也不能绕过。

开盒实拍只参考盖板、内盒与条包排布，不继承照片中的手、桌面或背景人物。多角度盒背的条码/经销信息并不完全一致；公式图标示10g而其他包装标示8g。保留原图作为外观证据，但不自行统一、推导或新增克重/剂量/认证功效唱词；成分名以产品档案为准。手机页是固定视觉参考，不代表实时价格/配送承诺。用户明确否定的六面大拼板与橙色黏稠液体示意图不在包中。

四张产品实拍来自 lymphloop-swap-claude（用户 2026-11-20 验证，旧的纸盒渲染图、条包渲染图、开盒照片已退役，备份在 `~/.codex/skills-backup/replace-product-prompts-timecode-retired-assets-2026-11-21/`）。按 `--product-form` 自动加载，形态怎么选见[产品与动作](product-rules.md)。饮用不加载液体图或成分海报；角色与场景截图始终从本次原片的当前片段提取，不能从这些固定照片继承。

## 接入实际调用

原片检测见[时间码识别](source-product-detection.md)，官方Pro给候选，agent 复核局部边界。`--stage reverse --product-form box|sachet|opened_sachet|sachet_and_opened_sachet|box_and_sachet|box_and_opened_sachet|screen_page`自动附加对应实拍图和产品档案，同时仍须传入当前段人物/场景图；新run（schema 5）Gemini只返回原片事实，生成提示词由agent按prompt_skeleton.py写。更适合镜头的额外角度可用`--image`追加。

官方原片检测与段落事实分析各有单一入口。段落事实分析只有 `--stage reverse`，必须用prompt-file提供契约并带response-json。生成候选由 agent 看一次帧板。
