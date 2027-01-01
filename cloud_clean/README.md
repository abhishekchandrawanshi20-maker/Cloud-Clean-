# Cloud Clean

A small **cloud file manager that finds and removes unwanted files** —
CS-508 Minor Project demo. It scans a simulated cloud folder, flags what is
safe to clean up, and moves it to a Trash folder. Nothing is ever deleted
permanently.

Built with **Python 3.12, Flask 3.1, SQLite and plain HTML/CSS/JavaScript**
(no frontend framework), so the whole project is easy to read and explain.

## Features

- **Scan** — walks `cloud_storage/`, hashes every file with **SHA-256**, and
  stores name, folder, size, modified date, file type and flags in SQLite.
- **Duplicate detection** — files with the same hash are a duplicate group;
  the copy with the shortest path stays the **Original**, the rest are marked
  **Duplicate**.
- **Flags** — `Large` (>= 5 MB), `Old` (not modified for over 365 days),
  `Junk` (`.tmp` / `.bak` / `.cache` extensions, or `Thumbs.db` / `.DS_Store`).
- **Trash** — moves selected files to `cloud_trash/` (keeping their folder
  path) and records them in a trash table. Nothing is deleted permanently.
- **Restore** — puts a trashed file back to its original path.
- **Storage report** — used vs the 100 MB quota, file counts, duplicate
  copies, junk files, recoverable space (duplicate copies + junk) and storage
  by file type.

## Quick start

```bash
pip install -r requirements.txt   # Flask 3.1
python seed.py                    # create 29 sample files + first scan
python app.py                     # http://localhost:5000
```

Log in with the demo account:

```
username: demo
password: demo123
```

Run the self-tests (6 checks against a sandbox copy, demo data untouched):

```bash
python dryrun.py                  # prints Pass/Fail, saves results.json
```

## Pages

| Page | Route | What it shows |
|---|---|---|
| Dashboard | `/` | storage bar, stat cards, "Scan Now", last scan time, storage by file type |
| My Files / Duplicates / Large / Old / Junk | `/files?f=all\|duplicates\|large\|old\|junk` | filter chips, file table with checkboxes and tags; duplicates view pre-selects the extra copies; live "N files selected · X MB can be recovered" summary |
| Trash | `/trash` | trashed files with a Restore button |

## API

| Method | Route | Purpose |
|---|---|---|
| POST | `/scan` | re-scan `cloud_storage/` |
| POST | `/trash` | move the selected files to `cloud_trash/` |
| POST | `/restore/<id>` | move a trashed file back to its original path |
| GET | `/api/stats` | all report numbers as JSON (needs login) |

## Project structure

```
app.py           Flask app: scan engine, SQLite catalog, pages and API routes
seed.py          deterministic sample data (29 files, 5 duplicate groups,
                 4 large, 7 old, 4 junk) + first scan
dryrun.py        6 test cases with Flask's test client -> results.json
templates/       server-rendered pages (base, login, dashboard, files, trash)
static/          style.css (plain CSS), app.js (small vanilla-JS helpers)
cloud_storage/   the simulated cloud (created by seed.py)
cloud_trash/     where trashed files go (created on demand)
cloudclean.db    SQLite database (created on first run)
```

## Notes

- The demo data is deterministic: `python seed.py` can be re-run at any time
  to reset `cloud_storage/`, `cloud_trash/` and the database.
- The storage paths can be overridden with the `CLOUD_STORAGE_DIR`,
  `CLOUD_TRASH_DIR` and `CLOUDCLEAN_DB` environment variables — `dryrun.py`
  uses this to test against a sandbox copy.
- Set the `PORT` environment variable to change the port (default 5000).
