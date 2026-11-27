# 固定资产与用途隔离

所有固定参考都在本技能 `assets/` 目录中，由 `assets/manifest.json` 列出并逐个校验 SHA256。严禁寻找外部临时目录或旧任务素材；先由 `asset_registry.py` 校验，缺失或损坏时立即报错，不静默替换。

| 用途 | 内置资产 |
|---|---|
| 纸盒（两张一起给） | `product/carton-views.jpg`（纸盒白底九视图）+ `product/carton-hand-scale.jpg`（真手拿盒，只管比例和握法） |
| 未开条包 | `product/sealed-packet-hand.jpg`（手持密封条包实拍） |
| 已开条包 | `product/opened-packet-hand.jpg`（手持已开条包实拍） |
| 独立可见液体的颜色 | `lymphloop-liquid-color.jpg` |
| 成分图片证据 | `lymphloop-formula.webp`、盒背图 |
| 手机商品页重拍 | `lymphloop-product-detail-page.png` |
| 竞品识别与残留质检 | `competitors/lymphoria-bottle-source.jpg`、`competitors/lymphoria-dropper-source.jpg` |
| 原片检测锚点 | `detection/lymphoria-anchor.png` |
| 漂浮水印模板（LYMPHORIA.CO 六处固定位置，仅扫描不进生成） | `watermarks/lymphoria-fixed.json` + `watermarks/lymphoria-fixed.npz` |
| 品牌、规格、成分、动作事实 | `product-profile.json` |
| 检测时间码与审计图字体 | `fonts/LiberationSans-Bold.ttf`（仅用于检测烧码与审计，不用于成片补字幕） |

## 隔离规则

- 竞品锚点与竞品 JPG 仅用于检测和残留质检，**严禁送入视频生成模型**（脚本按内容哈希拦截，改文件名也无法绕过）。
- 仅识别容器、胶头、滴管与标签；角色与场景截图始终从本片当前段提取，不从固定产品图继承手部、桌面或背景。
- 产品外观实拍按 `--product-form`（`box` / `sachet` / `opened_sachet` / `sachet_and_opened_sachet` / `box_and_sachet` / `box_and_opened_sachet` / `screen_page`）自动加载；饮用动作不加载液体图或成分海报；成分名以 `product-profile.json` 为准，不自行推演克重、剂量或认证功效唱词。
- 原片检测与单段画面事实均由当前 Agent 通过 `read_file` 原生看片完成，并用 `--import-candidates` / `--import-facts` 绑定缓存。
