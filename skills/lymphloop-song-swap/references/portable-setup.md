# 新设备一次初始化

技能自包含产品、手机页面、检测专用锚点与固定提示词、字体与脚本，不依赖另一技能或作者电脑目录。它仍需要可用Codex Agent、文件执行权限、网络、Python 3.10+和官方Google Gemini/APIMART有效权限与余额；不是仅输入Key就保证任何机器完美运行。

先找本机Python（优先3.11/3.12），缺失时使用可用的工作区依赖工具查找Codex随附运行时；不要猜作者绝对路径。Windows可用py -3。

```text
PYTHON scripts/bootstrap.py
PYTHON scripts/launch.py workflow.py doctor
```

bootstrap只在技能目录建立私有环境、准备FFmpeg/FFprobe、ASR英文small.en与西语small、校验包内资产/字体。不会修改全局Python或PATH。密钥由用户在自己的交互终端隐藏输入，系统安全存储提示由用户处理，不在聊天收集、不设明文fallback。

初始化成功后直接launch，不每条片再安装。更新技能或移动技能目录后按launch提示刷新本机setup，不拷贝旧机器的.venv/.runtime，也不链接原v6.0.1的运行环境或修改其目录。官方Google Key用于固定Pro原片检测，是本副本必要项；其他Gemini任务同样使用官方Google，APIMART用于Mini/Suno。本机已有系统凭据可安全读取；官方不是Aiberm的静默故障回退。

本副本默认缓存命名空间也独立为 `replace-product-prompts-timecode`，不写原v6.0.1的上传URL缓存或模型缓存。共享的仅是用户已配置的系统凭据读取；不自动替换密钥。

```text
PYTHON scripts/launch.py production_orchestrator.py init INPUT.mp4 --run RUN
PYTHON scripts/launch.py production_orchestrator.py next --run RUN
```

初始化不发付费任务；执行前仍需用户授权向实际服务上传本次素材并承担费用。已有同范围授权不重复逐段提问。

macOS/Linux/Windows环境准备代码均保留；依赖和公开模型要联网下载，不是离线包。不同平台驱动、权限、下载失败和服务故障应如实报告。新设备无历史替补库也可运行，同片素材动态提取；旧run跨机器路径迁移不属于自动能力。

维护者可用bootstrap --non-interactive --skip-credentials测试安装，用bootstrap --check只做本地检查。打包使用package_skill.py白名单：不带密钥、运行环境、个人视频、任务历史。初始化检查不等于已经通过云端生成实测。
