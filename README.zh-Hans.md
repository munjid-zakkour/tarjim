<div align="center">

# Tarjim · ترجِم

**下载视频及其字幕 —— 做到位。阿拉伯语优先、本地优先、尊重隐私。**

基于 `yt-dlp` + `ffmpeg`。CLI · TUI · 本地 Web 界面。macOS · Linux · Windows。

Apache-2.0 · 无广告 · 默认无遥测

[English](README.md) · [العربية](README.ar.md) · 简体中文 · [Español](README.es.md) · [Français](README.fr.md) · [Türkçe](README.tr.md) · [Deutsch](README.de.md)

</div>

> 翻译为草稿，欢迎校对 (needs-review)。状态：`2.0.0` 已发布 —— GitHub Releases 提供签名文件；PyPI/Docker 稍后。

## 为什么

下载带有**正确字幕**（尤其是正确的**阿拉伯语**字幕）的视频很麻烦。Tarjim 把这一切整合为一个工具，界面克制精致，支持七种语言。

## 功能（v2.0 目标）

- **来源：** 通过 yt-dlp 支持 1000+ 网站、播放列表/频道、直链 HTTP、HLS/DASH。
- **下载：** 格式/画质选择、仅音频、暂停/继续/取消、**重启后续传**、批量、并发、限速、自动重试。
- **删除模式：** 仅从历史删除，或同时删除文件（仅限下载目录内，经真实路径校验）。
- **字幕：** 任意语言、嵌入或单独保存、SRT/VTT/ASS、阿拉伯语 ASS 整形、本地 Whisper。
- **访问：** 可选的浏览器 Cookie、`cookies.txt`、代理/VPN 友好。
- **界面：** CLI、TUI、本地 Web 界面（仅 127.0.0.1，令牌保护）。
- **隐私安全：** 默认无遥测；已针对命令注入、SSRF、路径穿越加固。

## 安装

需要 Python ≥ 3.11，以及 PATH 中的 `yt-dlp` 和 `ffmpeg`。

```bash
pipx install tarjim            # 发布后 —— 或从源码：
pip install -e ".[web]"
```

## 快速开始

```bash
tarjim get "https://example.com/video" -o ~/Downloads
tarjim list
tarjim web
tarjim doctor
```

## 免责声明

**您对如何使用本工具负责**，并应尊重内容所有者的权利与网站条款。Tarjim 不绕过 DRM，也不绕过付费墙/订阅。见 [DISCLAIMER.md](DISCLAIMER.md)。

## 许可

[Apache-2.0](LICENSE)。
