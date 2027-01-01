<div align="center">

<img src="frontend/public/favicon.png" alt="Convenient Compressor logo" width="112">

# Convenient Compressor

**Make your photos and videos smaller, without them looking worse.**

For the screenshots, photos and videos that pile up on your drives. Everything runs on your own computer.

[![CI](https://github.com/akifzahin/convenient-compressor/actions/workflows/ci.yml/badge.svg)](https://github.com/akifzahin/convenient-compressor/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
![Platform: Windows](https://img.shields.io/badge/platform-Windows-blue.svg)
![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-3776AB.svg)

[Download](#download) · [Features](#features) · [Quick start](#quick-start) · [How it works](#how-it-works) · [Safety](#safety) · [Development](#development)

</div>

---

## Why

My drives were filling up with photos and videos, and I couldn't find an easy tool to shrink them. I also wanted
to learn how compression actually works. So I built my own.

It makes smaller copies you can keep or upload anywhere, shows you the savings before you commit, and never
uploads anything itself.

## Screenshots

| Start | Report |
|---|---|
| ![Start page](docs/screenshots/welcome.png) | ![Report page](docs/screenshots/report.png) |
| **Options** | **Done** |
| ![Options page](docs/screenshots/options.png) | ![Done page](docs/screenshots/done.png) |

<sub>Taken automatically with made-up sample files.</sub>

## Features

| | |
|---|---|
| 🖼️ **Photos** | WebP or JPEG with a quality check on every file, optional resizing, original dates kept |
| 🎬 **Videos** | H.265, H.264 or AV1, from 480p up to original resolution, with graphics card speed-up |
| 🎯 **Simple goals** | Balanced, Smallest or Best quality, with every detail adjustable |
| 👀 **See first** | Estimated savings and time, a before and after slider, and a quality check on real results |
| 📊 **Report** | What's worth compressing, best savings first, duplicates and similar photos, a running total |
| 🛡️ **Protection** | Ultra HDR photos, Motion Photos and HDR videos are left alone by default |
| ⚡ **Turbo scan** | Lists huge NTFS drives quickly (asks for permission once) |
| ⏯️ **Resumable** | Pause, or stop and continue later. Finished files are skipped |
| 🌙 **Overnight** | Run for a set number of hours, biggest savings first |

## Quick start

### Download

**[Get the latest `ConvenientCompressor.exe`](https://github.com/akifzahin/convenient-compressor/releases/latest)**
and double-click it. Nothing else to install.

Windows may say *Windows protected your PC*, because the app is not signed. Choose **More info**, then **Run anyway**.

### Run from source

**You need** Windows, [Python 3.8+](https://www.python.org/downloads/) (tick *Add python.exe to PATH*) and
[Node.js 20+](https://nodejs.org/).

```bash
git clone https://github.com/akifzahin/convenient-compressor.git
cd convenient-compressor
pip install pillow
cd frontend && npm install && cd ..
```

Then double-click **`scripts\dev.bat`**. It pulls the latest code, starts the app and opens it.

FFmpeg (for videos) is downloaded by the app the first time you need it. For `.heic` photos, also run
`pip install pillow-heif`.

<details>
<summary>Run without the development server</summary>

Build the interface once, then start the app with `run.bat`:

```bash
cd frontend
npm run build
```

</details>

## How it works

```mermaid
flowchart LR
    A[Select folders] --> B[Report] --> C[Options] --> D[Compress] --> E[Done]
```

Smaller copies are new files, saved next to the originals or in a folder you choose.

## Safety

- Originals are never changed.
- Removing them is a separate choice. Each copy is checked first, and originals go to the Recycle Bin.
- Drives without a Recycle Bin (network and removable drives) keep their originals.
- The app only listens on `127.0.0.1` and needs a secret that changes on every start.

## Development

```bash
pip install -r requirements-dev.txt
python -m pytest                      # backend tests
cd frontend && npm run build          # type check and build
```

| Folder | What is in it |
|---|---|
| [`compressor/`](compressor) | Python backend: web server, photo and video engines |
| [`frontend/`](frontend) | React interface (Vite, TypeScript, Tailwind, shadcn/ui) |
| [`tests/`](tests) | Tests that run the real server and engine |
| [`docs/`](docs/ARCHITECTURE.md) | How the pieces fit together |

## License

[MIT](LICENSE)
