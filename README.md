<div align="center">

# ⚡ BiliBatch

**Bilibili 视频批量下载器 — 扫码登录 · 列表获取 · 批量下载**

---

![Python](https://img.shields.io/badge/Python-3.10+-3776ab?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows-blue?logo=windows)
![License](https://img.shields.io/badge/License-GPL--3.0-green)
![Release](https://img.shields.io/github/v/release/liang1228/BiliBatch?color=ff6900)
![Downloads](https://img.shields.io/github/downloads/liang1228/BiliBatch/total?color=blueviolet)

[English](README_EN.md) | [中文](README.md)

</div>

---

## ✨ 功能

| 功能 | 说明 |
|---|---|
| 🔐 扫码登录 | B站 App 扫码自动获取 Cookie，无需手动复制 |
| 📋 视频列表 | 输入 UP主 空间链接，自动获取全部视频（抗限流） |
| ⬇️ 批量下载 | DASH 流下载 + ffmpeg 自动合并为 MP4 |
| 🎨 主题切换 | 亮色 / 暗色模式一键切换，设置持久化 |
| 🔍 搜索过滤 | 关键字搜索 + 分页浏览 |
| 📊 下载队列 | 暂停 / 恢复 / 取消 / 重试单个或全部任务 |
| 📁 分P支持 | 自动获取视频合集的所有分P |
| 📐 画质选择 | 最高画质 / 4K / 1080P / 720P / 480P |

## 📦 快速开始

### 下载 EXE（推荐）

前往 [Releases](https://github.com/liang1228/BiliBatch/releases/latest) 下载最新版 `BiliBatch.exe`，双击运行，无需安装 Python。

### 从源码运行

```bash
# 克隆仓库
git clone https://github.com/liang1228/BiliBatch.git
cd BiliBatch

# 安装依赖
pip install requests customtkinter

# 运行
python bilibatch.py
```

## 🖥️ 使用方法

### 1. 登录

首次启动会自动弹出扫码登录窗口，用 B站 App 扫码即可。

也可以在「设置」页手动粘贴 SESSDATA：
1. 浏览器打开 bilibili.com，按 F12 打开开发者工具
2. 切换到 Application → Cookies → `bilibili.com`
3. 找到 `SESSDATA`，复制值
4. 粘贴到设置页输入框，点击「保存」

### 2. 获取视频列表

在输入框粘贴 UP主 空间链接，点击「获取视频」：

```
https://space.bilibili.com/8482278
```

### 3. 下载

勾选需要的视频，选择画质和保存目录，点击「添加到下载队列」，切换到「下载管理」页查看进度。

## 🔧 技术细节

### API 流程

```
初始化（4个API，间隔1s）
├── GET /x/frontend/finger/spi      → buvid3
├── POST /ticket.v1/GenWebTicket     → bili_ticket
├── POST /gaia-gateway/ExClimbWuzhi  → 激活指纹
└── GET /x/web-interface/nav         → wbi keys

视频列表（单 session，顺序请求）
└── GET /x/space/wbi/arc/search     → 分页获取视频

下载流程
├── GET /x/web-interface/wbi/view   → 获取 cid
├── GET /x/player/wbi/playurl       → DASH 流 URL
├── 下载视频流 + 音频流
└── ffmpeg -c copy → 合并为 MP4
```

### 限流策略

- 初始化 4 个 API 调用，每个间隔 1 秒
- 视频列表顺序拉取，每页间隔 0.8 秒
- 412 限流自动退避重试（最多 6 次，5-8 秒 × 次数）
- 登录后限流配额提升约 5-10 倍

### 二维码生成

内置 `qr_gen.py` 纯 Python QR 码生成器，零外部依赖：
- GF(256) 有限域运算 + Reed-Solomon 纠错
- 支持 QR Version 1-10，Byte 模式，EC Level L
- 在 tkinter Canvas 上逐格绘制

## 📁 项目结构

```
BiliBatch/
├── bilibatch.py        # 主程序（GUI + API + 下载逻辑）
├── qr_gen.py           # 纯 Python QR 码生成器
├── README.md
├── LICENSE
└── .gitignore
```

## 📋 依赖

| 依赖 | 用途 | 必需 |
|---|---|---|
| Python 3.10+ | 运行环境 | ✅ |
| requests | HTTP 请求 | ✅ |
| customtkinter | GUI 框架 | ✅ |
| ffmpeg | 视频/音频流合并 | ✅ |
| qrcode | 二维码显示 | 可选 |

## 🤝 致谢

- [SocialSisterYi/bilibili-API-collect](https://github.com/SocialSisterYi/bilibili-API-collect) — B站 API 文档
- [ScottSloan/Bili23-Downloader](https://github.com/ScottSloan/Bili23-Downloader) — 参考实现

## 📄 License

[GPL-3.0](LICENSE)
