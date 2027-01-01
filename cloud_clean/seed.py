"""
seed.py — create the deterministic sample files inside cloud_storage/ and run
the first scan, so the dashboard has data the moment you open the app.

Run:  python seed.py
      (wipes cloud_storage/, cloud_trash/ and the database, then rebuilds
       them — safe to run any time)
"""
import hashlib
import os
import shutil
from datetime import datetime, timedelta, timezone

from app import STORAGE_DIR, TRASH_DIR, connect, init_db, run_scan

KB = 1024
MB = 1024 * KB

# (relative path, size in bytes, content key, age in days)
#   * files that share a content key are byte-identical -> SHA-256 duplicates
#   * size >= 5 MB -> "Large" flag
#   * age > 365    -> "Old" flag (modified time is backdated with os.utime)
#   * junk extensions/names -> "Junk" flag
FILES = [
    # Documents
    ("Documents/report.pdf", 48 * KB, "doc-report", 0),
    ("Documents/notes.txt", 2 * KB, "doc-notes", 0),
    ("Documents/resume.pdf", 120 * KB, "resume", 0),
    ("Documents/project_plan.docx", 6 * MB, "plan", 0),                # Large
    ("Documents/old_thesis.pdf", 300 * KB, "thesis", 800),             # Old
    ("Documents/budget_2023.xlsx", 90 * KB, "budget", 500),            # Old
    ("Documents/meeting_2019.docx", 75 * KB, "meeting", 900),          # Old
    ("Documents/temp_notes.tmp", 5 * KB, "junk-tmp", 0),               # Junk
    # Photos
    ("Photos/Trip/vacation.jpg", 96 * KB, "vacation", 0),
    ("Photos/family.png", 210 * KB, "family", 0),
    ("Photos/old_graduation.jpg", 150 * KB, "graduation", 700),        # Old
    ("Photos/wedding.jpg", 5 * MB + 512 * KB, "wedding", 0),           # Large
    ("Photos/Thumbs.db", 24 * KB, "thumbs", 0),                        # Junk
    # Videos
    ("Videos/clip.mp4", 320 * KB, "clip", 0),
    ("Videos/movie.mp4", 12 * MB, "movie", 0),                         # Large
    ("Videos/old_video.avi", 450 * KB, "old-video", 720),              # Old
    ("Videos/.DS_Store", 6 * KB, "ds-store", 0),                       # Junk
    # Downloads
    ("Downloads/notes_copy.txt", 2 * KB, "doc-notes", 0),              # Duplicate
    ("Downloads/installer.exe", 1536 * KB, "installer", 0),
    ("Downloads/software_pack.zip", 7 * MB + 512 * KB, "sw-pack", 0),  # Large
    ("Downloads/old_installer.exe", 800 * KB, "old-installer", 800),   # Old
    ("Downloads/recipe.pdf", 60 * KB, "recipe", 0),
    # Backup (copy dump -> most duplicate copies land here)
    ("Backup/old/report.pdf", 48 * KB, "doc-report", 0),               # Duplicate
    ("Backup/vacation.jpg", 96 * KB, "vacation", 0),                   # Duplicate
    ("Backup/notes.txt", 2 * KB, "doc-notes", 0),                      # Duplicate
    ("Backup/media/clip.mp4", 320 * KB, "clip", 0),                    # Duplicate
    ("Backup/apps/installer.exe", 1536 * KB, "installer", 0),          # Duplicate
    ("Backup/old_backup.zip", 1200 * KB, "old-backup", 1000),          # Old
    ("Backup/system.cache", 512 * KB, "sys-cache", 0),                 # Junk
]


def content_for(key, size):
    """Deterministic bytes for a key: same key (and size) -> same SHA-256."""
    digest = hashlib.sha256(key.encode()).digest()
    blocks = size // len(digest) + 1
    return (digest * blocks)[:size]


def build(force=False):
    """Write every sample file. force=True wipes folders + database first."""
    if force:
        shutil.rmtree(STORAGE_DIR, ignore_errors=True)
        shutil.rmtree(TRASH_DIR, ignore_errors=True)
        conn = connect()  # clear old trash/scan history for a clean start
        conn.execute("DELETE FROM trash")
        conn.execute("DELETE FROM scans")
        conn.commit()
        conn.close()
    for rel_path, size, key, age_days in FILES:
        path = STORAGE_DIR / rel_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content_for(key, size))
        if age_days:  # backdate the modified time -> "Old" flag
            past = (datetime.now(timezone.utc) - timedelta(days=age_days)).timestamp()
            os.utime(path, (past, past))
    init_db()
    return run_scan()


if __name__ == "__main__":
    result = build(force=True)
    print(f"Created {result['total_files']} sample files "
          f"({result['total_size'] / MB:.1f} MB) in {STORAGE_DIR}")
    print("Open the app and log in with  demo / demo123")
