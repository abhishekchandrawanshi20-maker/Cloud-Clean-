CLOUD CLEAN — CS-508 Minor Project (cloud file manager demo)
=============================================================

Cloud Clean scans a simulated cloud folder (cloud_storage/), finds duplicate
copies (identical SHA-256 hashes), large files (>= 5 MB), old files (untouched
for over a year) and junk files, and moves whatever you select to
cloud_trash/ — nothing is ever deleted permanently, and anything in the Trash
can be restored to its original path.

RUN INSTRUCTIONS
----------------
1. Install the one dependency (Python 3.12):
       pip install -r requirements.txt        # Flask 3.1

2. Create the 29 sample files and run the first scan:
       python seed.py

3. Start the app:
       python app.py
   Open http://localhost:5000 and log in with the demo account:
       username: demo        password: demo123
   (Set the PORT environment variable to use a different port.)

4. Run the self-tests (6 checks against a sandbox copy — the demo data is
   never touched):
       python dryrun.py
   Each test prints Pass/Fail and the results are saved to results.json.

WHAT'S WHERE
------------
app.py          Flask app: scan engine, SQLite catalog, pages and API routes
seed.py         Creates the deterministic sample files (29 files, 5 duplicate
                groups, 4 large, 7 old, 4 junk) and runs the first scan
dryrun.py       6 test cases using Flask's test client -> results.json
templates/      Server-rendered pages (dashboard, files, trash, login)
static/         style.css (plain CSS) and app.js (small vanilla-JS helpers)

FOLDERS AND DATA
----------------
cloud_storage/  The simulated cloud. Everything inside is scanned and listed.
cloud_trash/    Where "Move to Trash" puts files, keeping their folder path.
cloudclean.db   SQLite database (files catalog, trash table, scan history,
                demo user). Delete it and run seed.py to start fresh.

PAGES AND ROUTES
----------------
/                     Dashboard: storage bar, stat cards, "Scan Now", last
                      scan time, storage by file type
/files?f=all|duplicates|large|old|junk
                      Filter chips + file table with checkboxes and tags
                      (Original, Duplicate, Large, Old, Junk); the duplicates
                      view pre-selects the extra copies; JavaScript shows
                      "N files selected · X MB can be recovered" with
                      "Move to Trash" and "Cancel" buttons
/trash                Trashed files with a Restore button
POST /scan            Re-scan cloud_storage/
POST /trash           Move the selected files to cloud_trash/
POST /restore/<id>    Move a trashed file back to its original path
GET  /api/stats       All report numbers as JSON (needs login)

RULES (as per the CS-508 spec)
------------------------------
Large     = size >= 5 MB
Old       = not modified for over 365 days
Junk      = .tmp / .bak / .cache extensions, or Thumbs.db / .DS_Store
Duplicate = identical SHA-256; the copy with the shortest path stays "Original"
Quota     = 100 MB demo account

Optional: the paths can be overridden with the CLOUD_STORAGE_DIR,
CLOUD_TRASH_DIR and CLOUDCLEAN_DB environment variables (dryrun.py uses this
to test against a sandbox copy).
