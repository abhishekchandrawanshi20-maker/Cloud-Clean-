"""
Cloud Clean — a small cloud file manager that finds and removes unwanted files.

CS-508 Minor Project demo. The "cloud" is simulated by the cloud_storage/
folder on disk; anything you clean up is moved to cloud_trash/, so nothing is
ever deleted permanently.

Run:   python seed.py   -> create the sample files and run the first scan
       python app.py    -> start the web app (default http://localhost:5000)
Login: demo / demo123
"""
import hashlib
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path

from flask import (Flask, flash, g, jsonify, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

# ---------------------------------------------------------------------------
# Configuration — paths can be overridden with env vars (dryrun.py uses this
# to test against a sandbox copy instead of the real demo data).
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
STORAGE_DIR = Path(os.environ.get("CLOUD_STORAGE_DIR", BASE_DIR / "cloud_storage"))
TRASH_DIR = Path(os.environ.get("CLOUD_TRASH_DIR", BASE_DIR / "cloud_trash"))
DB_PATH = Path(os.environ.get("CLOUDCLEAN_DB", BASE_DIR / "cloudclean.db"))

QUOTA_BYTES = 100 * 1024 * 1024  # demo account quota: 100 MB
LARGE_BYTES = 5 * 1024 * 1024    # "Large" flag: 5 MB or more
OLD_DAYS = 365                   # "Old" flag: not modified for over a year
JUNK_EXTS = {".tmp", ".bak", ".cache"}
JUNK_NAMES = {"thumbs.db", ".ds_store"}

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "cloud-clean-demo")

# ---------------------------------------------------------------------------
# Database (SQLite)
# ---------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS files (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT NOT NULL,
    folder       TEXT NOT NULL,
    path         TEXT NOT NULL UNIQUE,
    size         INTEGER NOT NULL,
    modified     TEXT NOT NULL,
    file_type    TEXT NOT NULL,
    sha256       TEXT NOT NULL,
    is_duplicate INTEGER NOT NULL DEFAULT 0,
    is_large     INTEGER NOT NULL DEFAULT 0,
    is_old       INTEGER NOT NULL DEFAULT 0,
    is_junk      INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS trash (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL,
    orig_path  TEXT NOT NULL,
    trash_path TEXT NOT NULL,
    size       INTEGER NOT NULL,
    file_type  TEXT NOT NULL,
    sha256     TEXT NOT NULL,
    deleted_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS scans (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    scanned_at  TEXT NOT NULL,
    total_files INTEGER NOT NULL,
    total_size  INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL
);
"""


def connect():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Create the tables (if missing) and the demo account. Safe to re-run."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = connect()
    conn.executescript(SCHEMA)
    conn.execute(
        "INSERT OR IGNORE INTO users (username, password_hash) VALUES (?, ?)",
        ("demo", generate_password_hash("demo123")),
    )
    conn.commit()
    conn.close()


def get_db():
    """One SQLite connection per request, cached on flask.g."""
    if "db" not in g:
        g.db = connect()
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


init_db()

# ---------------------------------------------------------------------------
# Scan engine: walk cloud_storage/, hash every file, flag it
# ---------------------------------------------------------------------------
FILTERS = {
    "all": ("All files", "1 = 1"),
    "duplicates": ("Duplicates", "is_duplicate = 1"),
    "large": ("Large files", "is_large = 1"),
    "old": ("Old files", "is_old = 1"),
    "junk": ("Junk files", "is_junk = 1"),
}


def hash_file(path, chunk_size=1024 * 1024):
    """SHA-256 of a file, read in chunks (large files stay cheap on RAM)."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_junk_path(path):
    """Junk = .tmp/.bak/.cache extensions, or Thumbs.db / .DS_Store files."""
    return path.suffix.lower() in JUNK_EXTS or path.name.lower() in JUNK_NAMES


def run_scan():
    """Walk the storage folder and rebuild the `files` table from disk."""
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    rows = []
    for p in sorted(STORAGE_DIR.rglob("*")):
        if not p.is_file():
            continue
        stat = p.stat()
        modified = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
        folder = p.parent.relative_to(STORAGE_DIR).as_posix()
        rows.append({
            "name": p.name,
            "folder": "" if folder == "." else folder,
            "path": p.relative_to(STORAGE_DIR).as_posix(),
            "size": stat.st_size,
            "modified": modified.strftime("%Y-%m-%d %H:%M:%S"),
            "file_type": p.suffix.lower().lstrip(".") or "other",
            "sha256": hash_file(p),
            "is_duplicate": 0,
            "is_large": int(stat.st_size >= LARGE_BYTES),
            "is_old": int((now - modified) > timedelta(days=OLD_DAYS)),
            "is_junk": int(is_junk_path(p)),
        })

    # Duplicates: same SHA-256. The copy with the shortest path is kept as
    # the "Original"; every other copy in the group is a "Duplicate".
    by_hash = {}
    for row in rows:
        by_hash.setdefault(row["sha256"], []).append(row)
    for group in by_hash.values():
        group.sort(key=lambda r: (len(r["path"]), r["path"]))
        for row in group[1:]:
            row["is_duplicate"] = 1

    conn = connect()
    conn.execute("DELETE FROM files")
    conn.executemany(
        """INSERT INTO files (name, folder, path, size, modified, file_type,
           sha256, is_duplicate, is_large, is_old, is_junk)
           VALUES (:name, :folder, :path, :size, :modified, :file_type,
                   :sha256, :is_duplicate, :is_large, :is_old, :is_junk)""",
        rows,
    )
    conn.execute(
        "INSERT INTO scans (scanned_at, total_files, total_size) VALUES (?, ?, ?)",
        (now.strftime("%Y-%m-%d %H:%M:%S"), len(rows), sum(r["size"] for r in rows)),
    )
    conn.commit()
    conn.close()
    return {"total_files": len(rows), "total_size": sum(r["size"] for r in rows)}


# ---------------------------------------------------------------------------
# Storage report (dashboard + /api/stats)
# ---------------------------------------------------------------------------
def get_stats():
    """All report numbers, computed from the current catalog."""
    db = get_db()
    files = db.execute(
        "SELECT size, file_type, is_duplicate, is_large, is_old, is_junk FROM files"
    ).fetchall()
    used = sum(f["size"] for f in files)
    dup = [f for f in files if f["is_duplicate"]]
    junk = [f for f in files if f["is_junk"]]
    by_type = {}
    for f in files:
        t = by_type.setdefault(f["file_type"], {"type": f["file_type"], "count": 0, "size": 0})
        t["count"] += 1
        t["size"] += f["size"]
    last = db.execute("SELECT scanned_at FROM scans ORDER BY id DESC LIMIT 1").fetchone()
    trash_count = db.execute("SELECT COUNT(*) AS c FROM trash").fetchone()["c"]
    return {
        "quota_bytes": QUOTA_BYTES,
        "used_bytes": used,
        "used_pct": round(used * 100.0 / QUOTA_BYTES, 1),
        "free_bytes": max(QUOTA_BYTES - used, 0),
        "total_files": len(files),
        "duplicate_copies": len(dup),
        "duplicate_bytes": sum(f["size"] for f in dup),
        "large_files": sum(f["is_large"] for f in files),
        "old_files": sum(f["is_old"] for f in files),
        "junk_files": len(junk),
        "junk_bytes": sum(f["size"] for f in junk),
        "recoverable_bytes": sum(f["size"] for f in dup) + sum(f["size"] for f in junk),
        "trash_count": trash_count,
        "last_scan": last["scanned_at"] if last else None,
        "by_type": sorted(by_type.values(), key=lambda t: -t["size"]),
    }


# ---------------------------------------------------------------------------
# Auth (simple demo login)
# ---------------------------------------------------------------------------
def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapper


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = get_db().execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            flash("Welcome back! Demo account quota: 100 MB.", "success")
            return redirect(url_for("dashboard"))
        flash("Wrong username or password. (Demo login: demo / demo123)", "error")
    return render_template("login.html", page="Login")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
@app.route("/")
@login_required
def dashboard():
    return render_template("dashboard.html", page="Dashboard", nav="dashboard", s=get_stats())


@app.route("/files")
@login_required
def files_page():
    f = request.args.get("f", "all")
    if f not in FILTERS:
        f = "all"
    label, where = FILTERS[f]
    db = get_db()
    rows = db.execute(
        f"SELECT * FROM files WHERE {where} ORDER BY size DESC, path"
    ).fetchall()
    counts = {
        key: db.execute(f"SELECT COUNT(*) AS c FROM files WHERE {w}").fetchone()["c"]
        for key, (_lbl, w) in FILTERS.items()
    }
    # hashes that appear in more than one file -> these rows get an
    # "Original" or "Duplicate" tag; everything else only shows its flags
    dup_hashes = {
        r["sha256"] for r in db.execute(
            "SELECT sha256 FROM files GROUP BY sha256 HAVING COUNT(*) > 1"
        )
    }
    return render_template(
        "files.html", page="My Files" if f == "all" else label, nav=f,
        rows=rows, filters=FILTERS, counts=counts, current=f, dup_hashes=dup_hashes,
    )


@app.route("/trash")
@login_required
def trash_page():
    rows = get_db().execute("SELECT * FROM trash ORDER BY id DESC").fetchall()
    return render_template("trash.html", page="Trash", nav="trash", rows=rows)


# ---------------------------------------------------------------------------
# Actions
# ---------------------------------------------------------------------------
@app.post("/scan")
@login_required
def scan():
    result = run_scan()
    flash(
        f"Scan complete: {result['total_files']} files, "
        f"{fmt_bytes(result['total_size'])} in cloud_storage/.",
        "success",
    )
    return redirect(url_for("dashboard"))


@app.post("/trash")
@login_required
def trash_files():
    ids = [int(v) for v in request.form.getlist("ids") if str(v).isdigit()]
    moved, freed = 0, 0
    for file_id in ids:
        db = get_db()
        row = db.execute("SELECT * FROM files WHERE id = ?", (file_id,)).fetchone()
        if row is None:
            continue
        src = STORAGE_DIR / row["path"]
        dst = TRASH_DIR / row["path"]  # keep the folder path inside the trash
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.exists():
            src.replace(dst)
        db.execute(
            "INSERT INTO trash (name, orig_path, trash_path, size, file_type, sha256, deleted_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (row["name"], row["path"], row["path"], row["size"], row["file_type"],
             row["sha256"], datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")),
        )
        db.execute("DELETE FROM files WHERE id = ?", (file_id,))
        moved += 1
        freed += row["size"]
    if get_db().in_transaction:
        get_db().commit()
    if moved:
        flash(
            f"Moved {moved} file(s) to Trash — {fmt_bytes(freed)} freed. "
            "You can restore them any time.",
            "success",
        )
        nxt = request.form.get("next", "/files?f=all")
        if nxt.startswith("/") and not nxt.startswith("//"):
            return redirect(nxt)
    else:
        flash("No files were selected.", "error")
    return redirect(url_for("files_page", f="all"))


@app.post("/restore/<int:file_id>")
@login_required
def restore(file_id):
    db = get_db()
    row = db.execute("SELECT * FROM trash WHERE id = ?", (file_id,)).fetchone()
    if row is None:
        flash("That trash item no longer exists.", "error")
        return redirect(url_for("trash_page"))
    src = TRASH_DIR / row["trash_path"]
    dst = STORAGE_DIR / row["orig_path"]  # back to where it came from
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.exists():
        src.replace(dst)
    db.execute("DELETE FROM trash WHERE id = ?", (file_id,))
    db.commit()
    run_scan()  # refresh the catalog so the file shows up again
    flash(f"Restored {row['name']} to {row['orig_path']}.", "success")
    return redirect(url_for("trash_page"))


@app.get("/api/stats")
@login_required
def api_stats():
    return jsonify(get_stats())


# ---------------------------------------------------------------------------
# Template helpers
# ---------------------------------------------------------------------------
@app.template_filter("bytes")
def fmt_bytes(value):
    """Human-readable size: 2048 -> '2.0 KB'."""
    size = float(value)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{int(size)} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port)
