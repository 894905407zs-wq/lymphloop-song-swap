# LymphLoop Song Swap（Antigravity 插件）

把英语或西语的竞品音乐剧广告换成 yesnap LymphLoop 成片的 Antigravity 技能。识别、看片、写提示词由 Antigravity Agent 自己完成，视频生成走 100x MiniMax H3，改词嫁接走 APIMART Suno。

完整流程见 [SKILL.md](skills/lymphloop-song-swap/SKILL.md)。

## 一键安装

需要先装好 Antigravity 和 Git。在终端里运行下面这一条命令，插件就会出现在 Antigravity 里，不用重启。

macOS / Linux：

```bash
git clone https://github.com/894905407zs-wq/lymphloop-song-swap.git ~/.gemini/config/plugins/lymphloop-song-swap
```

Windows（PowerShell）：

```powershell
git clone https://github.com/894905407zs-wq/lymphloop-song-swap.git "$env:USERPROFILE\.gemini\config\plugins\lymphloop-song-swap"
```

装好后在 Antigravity 的 Customizations 页面能看到 **LymphLoop Song Swap**，在对话里直接说“用 lymphloop-song-swap 处理这条原片”即可调用。

## 更新与卸载

更新到最新版：

```bash
git -C ~/.gemini/config/plugins/lymphloop-song-swap pull
```

卸载：在 Antigravity 的 Customizations 页面里卸载，或直接删除 `~/.gemini/config/plugins/lymphloop-song-swap` 文件夹。

## 首次使用前要准备的

安装命令只放好了技能文件。真正跑片子之前，每台电脑还要准备下面几样，都不随仓库分发：

| 需要什么 | 用途 | 怎么准备 |
|---|---|---|
| Python 3.10 或更新 | 运行脚本 | 运行一次 `python3 scripts/bootstrap.py`，它会在技能目录里建私有环境，下载依赖、FFmpeg 和 Whisper 模型 |
| Node.js | 100x 客户端 | 自行安装 |
| 100x MCP 插件和账号 | 视频生成（付费） | 按 [kezd088/100x-mcp](https://github.com/kezd088/100x-mcp) 的说明安装并登录。默认位置是 `~/.codex/plugin-sources/100x-mcp`，装在别处时把环境变量 `X100_PLUGIN` 指到其中的 `plugins/100x` 目录 |
| APIMART 密钥 | Suno 改词嫁接（付费） | 初始化时按提示在自己的终端里隐藏输入，存进系统钥匙串；之后可用 `scripts/credentials.py set apimart` 更换 |

初始化命令（在 `skills/lymphloop-song-swap` 目录下运行）：

macOS / Linux：

```bash
python3 scripts/bootstrap.py --non-interactive --skip-credentials
python3 scripts/credentials.py set apimart
.venv/bin/python scripts/launch.py workflow.py doctor
```

Windows（PowerShell，会自动安装跨平台 `rapidocr-onnxruntime` 替代 macOS Vision OCR）：

```powershell
py -3 scripts\bootstrap.py --non-interactive --skip-credentials
py -3 scripts\credentials.py set apimart
.venv\Scripts\python.exe scripts\launch.py workflow.py doctor
```

也可以直接让 Antigravity 来做：安装后对它说“按 portable-setup.md 初始化 lymphloop-song-swap”。细节见 [portable-setup.md](skills/lymphloop-song-swap/references/portable-setup.md) 和 [api-and-credentials.md](skills/lymphloop-song-swap/references/api-and-credentials.md)。

## 注意

- 密钥、运行环境、模型缓存和任何任务历史都不在仓库里，每个使用者用自己的账号和余额。
- 视频生成和 Suno 嫁接会产生费用，由使用者自己的 100x 和 APIMART 账号承担。
- 仓库里的 yesnap LymphLoop 产品图和竞品识别参考帧仅供本技能识别与生成参考，不授予任何商标、图片或原视频的权利，见 [THIRD_PARTY_NOTICES.md](skills/lymphloop-song-swap/THIRD_PARTY_NOTICES.md)。
