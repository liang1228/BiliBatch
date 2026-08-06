# BiliBatch

Bilibili 视频批量下载器，支持扫码登录、视频列表获取、批量下载。

## 功能

- 🔐 扫码登录 / Cookie 管理
- 📋 UP主视频列表获取
- ⬇️ 批量下载视频（DASH 流 + ffmpeg 合并）
- 🎨 亮色/暗色主题切换
- 🔍 视频搜索过滤
- 📊 下载队列管理（暂停/恢复/取消/重试）

## 使用

### 安装依赖

```bash
pip install requests customtkinter
```

### 运行

```bash
python bilibatch.py
```

### 打包为 EXE

```bash
pyinstaller --onefile --windowed --name BiliBatch \
  --hidden-import=qr_gen --hidden-import=qrcode.main \
  --add-binary "path/to/ffmpeg.exe;." \
  bilibatch.py
```

## 依赖

- Python 3.10+
- requests
- customtkinter
- qrcode（可选，用于二维码显示）
- ffmpeg（用于视频/音频流合并）

## 截图

运行后输入 B站 UP主 空间链接即可获取视频列表并批量下载。
