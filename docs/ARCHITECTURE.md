# Architecture

```
Browser (React)  <->  /api/* JSON  <->  Python server (127.0.0.1)  <->  Pillow / FFmpeg / SQLite
```

## Flow
welcome -> select -> (setup, if there are videos and no FFmpeg) -> report -> options -> progress -> results

## Backend (`compressor/`)
Imports only go downwards, never in a circle.

| Module | Job |
|---|---|
| `core` | settings, shared state |
| `state` | log file, SQLite resume database |
| `probe` | reads video headers |
| `ffmpeg` | builds and runs FFmpeg, downloads it |
| `images` | folder scan, photo and video compression |
| `estimate` | savings and time from test samples |
| `special` | finds Ultra HDR, Motion Photos and HDR videos |
| `delete` | safety checks, Recycle Bin |
| `reports` | run reports, the job runner, disk space check |
| `dups` | duplicate finder |
| `turbo` | fast NTFS scan |
| `desktop` | opens the interface |
| `selftest` | `--selftest` |
| `server` | HTTP API and start-up |

FFmpeg is the video engine. HandBrake is used only when FFmpeg is missing.

## Frontend (`frontend/src`)
`app` (wiring) > `features` (one folder per screen) > `shared` (ui, hooks, lib).
State lives in one zustand store (`shared/lib/store.ts`). The API client is `shared/lib/api.ts`.

## Data
Database, settings, logs, reports and the downloaded FFmpeg live in `%LOCALAPPDATA%\ConvenientCompressor`
(override with `CC_DATA_DIR`).
