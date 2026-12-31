# Convenient Compressor

Local app that shrinks PS4/PS5 and phone screenshots and videos so they are cheap to keep in Google Photos.
Python backend (stdlib web server) + React frontend. Windows is the main target; it ships later as a single `.exe`.

## Commands
- Dev (both servers): double-click `scripts\dev.bat` (one window, runs `scripts\dev.py`), or run `py convenient_compressor.py` with env `CC_DEV=1` (port 8765, token "dev") and `npm run dev` in `frontend/` (port 5173, proxies /api).
- Restart the Python process after any backend change. Vite reloads the frontend by itself.
- Check the frontend: `cd frontend && npm run build` (runs `tsc -b` then `vite build`). Run it when the frontend logic changes (see Checks).
- Check the backend: `py -m pytest` (about 30 s). See Checks for when.
- Click-through tests: `py -m pytest e2e` (Playwright, needs a built frontend). CI runs them on every push; add one when you add a screen or option.
- Production: the backend serves `frontend/dist` and injects the per-run token. Without a build it shows a short page saying how to build.

## Layout
- `convenient_compressor.py`: tiny start-up file (folder pickers, --selftest, calls main).
- `compressor/`: the backend, one module per job: core (config, shared state), state (logging + SQLite), probe, ffmpeg, images, qr, phone, reports, skiptest, delete, estimate, special, dups, turbo, desktop, selftest, server (HTTP API + main). Imports only go downwards, never in a circle.
- `tests/`: pytest tests that run the real server and engine against a temp data folder.
- `frontend/src/app`: entry (`main.tsx`), `App.tsx` step router, `shell.tsx`, global CSS/theme.
- `frontend/src/features/<name>`: one folder per screen (welcome, select, setup, report, options, progress, results) with feature-only components.
- `frontend/src/shared`: `ui/` (shadcn), `components/`, `hooks/`, `lib/` (api client, zustand store, formatters).
- Import rule: `app` may import `features` and `shared`; `features` import `shared` only, never each other; `shared` imports nothing from `features`/`app`. Use the `@/` alias.

## Conventions
- UI: simple, not overwhelming. One big savings number, progress bars, plain words. Sentence case, no jargon.
- Never delete or overwrite a user's original file without the explicit delete step ("Replace as I go" counts: off by default, warned and confirmed). Outputs are new files with suffixes (`_ccsmall.jpg`, `.webp`, `_cc480p`, ...).
- Files already compressed (the `_cc` mark) are skipped. An old-style name (`_480p`, `_small`) is skipped only if the history lists it as ours or its original sits next to it (bigger, same "date modified"). Ultra HDR / Motion Photo / HDR files are protected unless the user opts out.
- Backend binds to 127.0.0.1 only, checks Host and the `X-Token` header, and exits when the browser stops pinging.
- Runtime data (database, settings, logs, reports, downloaded FFmpeg) lives in %LOCALAPPDATA%\ConvenientCompressor (override with CC_DATA_DIR), not in the repo.
- Do not commit binaries, secrets or `.env`.

## Checks
Match the checks to the risk, and always say what was skipped.
- Icons, styling, text, editor settings: no checks needed.
- Small logic changes: quick local tests.
- Anything that deletes, moves or skips the user's files, and every merge into `main`: all checks, and wait for CI to pass.

## Working rules
- Small steps, one at a time. Keep copy-pastable, complete code.
- Claude may commit and push straight to `main`; keep CI green. Never force-push.

