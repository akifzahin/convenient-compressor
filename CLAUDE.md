# Convenient Compressor

Local app that shrinks PS4/PS5 and phone screenshots and videos so they are cheap to keep in Google Photos.
Python backend (stdlib web server) + React frontend. Windows is the main target; it ships later as a single `.exe`.

## Commands
- Dev (both servers): double-click `dev.bat`, or run `py convenient_compressor.py` with env `CC_DEV=1` (port 8765, token "dev") and `npm run dev` in `frontend/` (port 5173, proxies /api).
- Restart the Python process after any backend change. Vite reloads the frontend by itself.
- Check the frontend: `cd frontend && npm run build` (runs `tsc -b` then `vite build`). It must pass before committing.
- Check the backend: `py convenient_compressor.py --selftest` (waits for Enter), plus `py -m py_compile convenient_compressor.py`.
- Production: the backend serves `frontend/dist` and injects the per-run token. Without a build it falls back to the old classic UI at `/classic`.

## Layout
- `convenient_compressor.py`: whole backend (server, scan, Pillow images, FFmpeg video engine, SQLite resume DB, protection of Ultra HDR/Motion Photo). To be split into a package later.
- `frontend/src/app`: entry (`main.tsx`), `App.tsx` step router, `shell.tsx`, global CSS/theme.
- `frontend/src/features/<name>`: one folder per screen (welcome, select, setup, report, options, progress, results, history, speed, settings) with feature-only components.
- `frontend/src/shared`: `ui/` (shadcn), `components/`, `hooks/`, `lib/` (api client, zustand store, formatters).
- Import rule: `app` may import `features` and `shared`; `features` import `shared` only, never each other; `shared` imports nothing from `features`/`app`. Use the `@/` alias.

## Conventions
- UI: simple, not overwhelming. One big savings number, progress bars, plain words. Sentence case, no jargon.
- Never delete or overwrite a user's original file without the explicit delete step. Outputs are new files with suffixes (`_small.jpg`, `.webp`, `_480p`, ...).
- Files already compressed (matching suffix) are skipped. Ultra HDR / Motion Photo / HDR files are protected unless the user opts out.
- Backend binds to 127.0.0.1 only, checks Host and the `X-Token` header, and exits when the browser stops pinging.
- Runtime data (`squeezer.db*`, `logs/`, `reports/`, `settings.json`, `ffmpeg/`) is git-ignored. Never commit it.
- Do not commit binaries, secrets or `.env`.

## Working rules
- Small steps, one at a time. Keep copy-pastable, complete code.
- Never force-push. The owner runs `git push`.
