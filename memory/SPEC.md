# Cloud Clean — living spec

CS-508 Minor Project: a cloud file manager that finds and removes unwanted
files. Kept deliberately simple (student demo).

## Stack (intentionally different from the pod template)
- Flask 3.1 + SQLite (`sqlite3`), server-rendered HTML + plain CSS + vanilla
  JS. No React, no FastAPI, no Mongo in the app itself.
- App lives in `/app/cloud_clean` (deliverables: `app.py`, `seed.py`,
  `dryrun.py`, `README.txt`; plus `README.md` and `requirements.txt`).
- "Cloud" = `cloud_storage/`, Trash = `cloud_trash/`, DB = `cloudclean.db`
  (all next to `app.py`; overridable via `CLOUD_STORAGE_DIR`,
  `CLOUD_TRASH_DIR`, `CLOUDCLEAN_DB` env vars).
- Quota 100 MB. Flags: Large >= 5 MB; Old > 365 days; Junk = .tmp/.bak/.cache
  or Thumbs.db/.DS_Store. Duplicates = same SHA-256; shortest relative path
  kept as "Original" (tie -> alphabetical).

## Pod wiring (supervisor conf is read-only, so its contract is kept)
- supervisor "backend": `uvicorn server:app` on 8001 — `/app/backend/server.py`
  is a `WSGIMiddleware` bridge that serves the Flask app.
- supervisor "frontend": Vite on 3000 (the preview URL) — `vite.config.ts`
  proxies every app path
  (`^/(api|static|login|logout|files|trash|scan|restore)(/|\?|$)` and `^/$`)
  to 8001.
- IMPORTANT: backend `--reload` only watches `/app/backend`, so after Flask
  code edits run `sudo supervisorctl restart backend frontend` (frontend only
  after vite.config edits).
- Health: `curl -s http://localhost:3000/login` (200 HTML). Public URL serves
  the same app.

## Routes
- GET `/` dashboard, GET `/files?f=all|duplicates|large|old|junk`, GET `/trash`
- GET/POST `/login`, GET `/logout`
- POST `/scan`, POST `/trash` (form `ids[]` + `next`), POST `/restore/<id>`
- GET `/api/stats` (JSON)
- All routes except `/login` + `/static/*` require login (Flask session cookie).

## Pages
- Dashboard: storage bar (used vs 100 MB), 4 stat cards (files scanned,
  duplicate copies, junk files, recoverable), Scan Now button, last scan time,
  storage-by-type table, recoverable breakdown.
- Files: filter chips with counts, table (checkbox, name, folder, size,
  modified, tag badges). Duplicates view pre-selects duplicate copies.
  Sticky selection bar: "N files selected · X MB can be recovered" +
  Move to Trash (confirm dialog) + Cancel (deselects). app.js does the
  selection math.
- Trash: table with per-row Restore button; empty state.

## Seed data (`python seed.py` — wipes + rebuilds demo data, deterministic)
- 29 files in Documents, Photos/Trip, Videos, Downloads, Backup/{apps,media,old}
- 5 duplicate groups -> 6 extra copies (doc-report, vacation, doc-notes x3,
  clip, installer); 4 large (6, 5.5, 12, 7.5 MB); 7 old (os.utime backdating);
  4 junk (temp_notes.tmp, Thumbs.db, .DS_Store, system.cache); 3 plain.
- Total ~38.8 MB of the 100 MB quota. Re-run any time to reset the demo.

## Testing
- `python dryrun.py`: 6 tests with Flask's test client against a SANDBOX
  (temp dir via env overrides above) — demo data untouched. Prints Pass/Fail
  and writes `results.json` next to itself.
- Expected numbers are re-derived from the seed manifest independently in
  dryrun.py (spec rules re-implemented there on purpose).

## Accounts
- Login: demo / demo123 (see memory/test_credentials.md).
