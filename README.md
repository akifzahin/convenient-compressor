# Convenient Compressor

Shrink photos, screenshots and videos for cloud storage (Google Photos and similar) without visible quality loss. Everything runs on your own computer: nothing is uploaded anywhere.

Built for PS4/PS5 captures and Android phone media, but it works on any photos and videos.

## How it works

1. **Select** folders or files.
2. **Report**: see what you have (by type, folder and year) and optionally start with the biggest files.
3. **Options**: pick quality, the output format and where the smaller copies go. A live estimate shows how much you will save, and a before/after slider lets you check the quality on one of your own files.
4. **Compress**: progress, time left and space freed so far.
5. **Done**: where your files are, and an optional step that moves the originals to the Recycle Bin (each original is checked against its smaller copy first).

## Features

- **Photos** to WebP or JPEG using a quality ladder with a PSNR check. Original dates are kept.
- **Videos** with FFmpeg as H.265 (HEVC) or H.264: fast NVIDIA mode, or smaller/smallest CPU modes. HandBrake is used as a fallback.
- Protects Ultra HDR, Motion Photos and HDR / Dolby Vision files.
- Resumable runs (`squeezer.db`), duplicate finder, history, speed test, light and dark theme.
- The video tool (FFmpeg) is downloaded automatically the first time you add videos (about 90 MB, SHA-256 checked).

## Run it

Requirements: Python 3.8 or newer and Pillow. Optional: pillow-heif for HEIC photos.

```
py convenient_compressor.py
```

On Windows you can also double-click `run.bat`, which checks Python and installs Pillow.

### Build the interface (once)

The interface is a React app in `frontend/`. Node.js 20 or newer is needed.

```
cd frontend
npm install
npm run build
```

Python then serves `frontend/dist`. Without a build it shows the older "classic" interface.

### Develop the interface

```
# terminal 1 (from the project folder)
$env:CC_DEV="1"; py convenient_compressor.py

# terminal 2
cd frontend
npm run dev
```

Open the address that `npm run dev` prints (http://localhost:5173). The page talks to the Python server on port 8765.

### Optional app window

`pip install pywebview`, then `py convenient_compressor.py --window` opens the app in its own window instead of the browser. In that window, files dropped onto the Select screen keep their paths. This mode is experimental.

## Single .exe

A PyInstaller build kit is planned for the React interface. The old kit builds the classic interface only.

## Project layout

- `convenient_compressor.py`: the whole backend (a small local web server, image and video engines, resume database).
- `frontend/`: the React interface (Vite, TypeScript, Tailwind, shadcn/ui, Recharts).

## Safety

- Originals are never touched until you choose to move them to the Recycle Bin, and each is verified first.
- The server listens only on `127.0.0.1` and requires a per-run token.

## License

MIT
