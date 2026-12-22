# Architecture

Browser (React) <-> `/api/*` JSON <-> Python server (127.0.0.1) <-> Pillow / FFmpeg / SQLite.

## Flow
welcome -> select -> (setup, if videos and no FFmpeg) -> report -> options -> progress -> results.
History, Speed and Settings open from the corner menu.

## Backend
Single file for now. Main parts: scan, estimate (`quick_est`), process (images via Pillow, videos via FFmpeg with GPU -> CPU fallback), resume DB, settings store, history from `reports/history.csv`, duplicate check.

## Frontend
Feature-sliced: `app` (wiring) > `features` (screens) > `shared` (ui, hooks, lib). State lives in one zustand store (`shared/lib/store.ts`); the API client is `shared/lib/api.ts`.

## Planned
Backend split into a package with pytest tests, runtime data moved out of the project folder, CI, and a PyInstaller `.exe` release.
