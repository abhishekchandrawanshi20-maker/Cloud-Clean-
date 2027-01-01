"""
dryrun.py — self-test for Cloud Clean, using Flask's test client.

The 6 checks compare the app's behaviour with the known seed data (the file
manifest in seed.py). Everything runs against a throwaway sandbox copy
(separate folders + separate database), so the demo data in cloud_storage/
is never touched and the tests are repeatable.

Run:  python dryrun.py
      -> prints Pass/Fail for each test and saves the results to results.json
"""
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path

# ---------------------------------------------------------------------------
# 0. Point the app at a sandbox copy BEFORE importing it.
# ---------------------------------------------------------------------------
SANDBOX = Path(tempfile.gettempdir()) / "cloudclean_dryrun"
shutil.rmtree(SANDBOX, ignore_errors=True)
os.environ["CLOUD_STORAGE_DIR"] = str(SANDBOX / "cloud_storage")
os.environ["CLOUD_TRASH_DIR"] = str(SANDBOX / "cloud_trash")
os.environ["CLOUDCLEAN_DB"] = str(SANDBOX / "dryrun.db")

import seed                                            # noqa: E402
from app import STORAGE_DIR, TRASH_DIR, app, hash_file  # noqa: E402

KB, MB = 1024, 1024 * 1024

# ---------------------------------------------------------------------------
# 1. Expected values, re-derived from the spec rules (not from app code).
# ---------------------------------------------------------------------------
LARGE_LIMIT = 5 * MB      # Large = 5 MB or more
OLD_LIMIT_DAYS = 365      # Old = not modified for over 365 days
JUNK_EXTS = {".tmp", ".bak", ".cache"}
JUNK_NAMES = {"thumbs.db", ".ds_store"}


def expected():
    """Compute every expected number straight from the seed manifest."""
    groups, junk, large, old = {}, set(), set(), set()
    for rel_path, size, key, age_days in seed.FILES:
        groups.setdefault(key, []).append((rel_path, size))
        if Path(rel_path).suffix.lower() in JUNK_EXTS or Path(rel_path).name.lower() in JUNK_NAMES:
            junk.add(rel_path)
        if size >= LARGE_LIMIT:
            large.add(rel_path)
        if age_days > OLD_LIMIT_DAYS:
            old.add(rel_path)
    dups = set()
    for members in groups.values():
        members.sort(key=lambda m: (len(m[0]), m[0]))  # shortest path = Original
        dups.update(rel for rel, _size in members[1:])
    sizes = {rel: size for rel, size, _k, _a in seed.FILES}
    return {
        "n_files": len(seed.FILES),
        "total_size": sum(size for _r, size, _k, _a in seed.FILES),
        "dup_groups": sum(1 for m in groups.values() if len(m) > 1),
        "dup_paths": dups,
        "dup_bytes": sum(sizes[rel] for rel in dups),
        "junk_paths": junk,
        "junk_bytes": sum(sizes[rel] for rel in junk),
        "large_paths": large,
        "old_paths": old,
    }


EXP = expected()
RESULTS = []
client = app.test_client()


def check(num, name, fn):
    """Run one test case and record/print its Pass/Fail outcome."""
    try:
        detail = fn() or ""
        RESULTS.append({"test": f"{num}. {name}", "status": "Pass", "detail": detail})
        print(f"{num}. {name} — Pass" + (f" ({detail})" if detail else ""))
    except Exception as err:  # any failure is a Fail for the report
        RESULTS.append({"test": f"{num}. {name}", "status": "Fail", "detail": str(err)})
        print(f"{num}. {name} — Fail ({err})")


def db_query(sql, params=()):
    """Small helper: run a query on the sandbox database."""
    conn = sqlite3.connect(os.environ["CLOUDCLEAN_DB"])
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return rows


def login():
    r = client.post("/login", data={"username": "demo", "password": "demo123"})
    assert r.status_code == 302, f"login should redirect, got HTTP {r.status_code}"


# ---------------------------------------------------------------------------
# The 6 test cases
# ---------------------------------------------------------------------------
def t1_dashboard():
    login()
    r = client.get("/")
    assert r.status_code == 200, f"dashboard HTTP {r.status_code}, expected 200"
    html = r.get_data(as_text=True)
    for needle in ("Cloud Clean", "Scan Now", "Files scanned", "Recoverable"):
        assert needle in html, f"dashboard is missing '{needle}'"
    return "HTTP 200, stat cards and Scan Now present"


def t2_scan():
    r = client.post("/scan")
    assert r.status_code == 302, f"POST /scan HTTP {r.status_code}, expected 302"
    stats = client.get("/api/stats").get_json()
    assert stats["total_files"] == EXP["n_files"], \
        f"expected {EXP['n_files']} files, got {stats['total_files']}"
    assert stats["used_bytes"] == EXP["total_size"], \
        f"expected {EXP['total_size']} bytes, got {stats['used_bytes']}"
    paths = {row[0] for row in db_query("SELECT path FROM files")}
    assert paths == {f[0] for f in seed.FILES}, "catalog paths do not match the seed manifest"
    return f"{stats['total_files']} files, {stats['used_bytes'] / MB:.2f} MB total"


def t3_duplicates():
    stats = client.get("/api/stats").get_json()
    assert stats["duplicate_copies"] == len(EXP["dup_paths"]), \
        f"expected {len(EXP['dup_paths'])} duplicate copies, got {stats['duplicate_copies']}"
    rows = db_query("SELECT path, sha256, is_duplicate FROM files")
    by_hash = {}
    for path, sha, _dup in rows:
        by_hash.setdefault(sha, []).append(path)
    multi = {sha: paths for sha, paths in by_hash.items() if len(paths) > 1}
    assert len(multi) == EXP["dup_groups"], \
        f"expected {EXP['dup_groups']} duplicate groups, got {len(multi)}"
    dup_rows = {path for path, _sha, dup in rows if dup}
    assert dup_rows == EXP["dup_paths"], \
        f"duplicate set mismatch: {sorted(dup_rows ^ EXP['dup_paths'])}"
    for sha, paths in multi.items():  # the shortest path must stay the Original
        shortest = min(paths, key=lambda p: (len(p), p))
        assert shortest not in dup_rows, f"original {shortest} is marked as Duplicate"
    return f"{len(multi)} groups, {len(dup_rows)} extra copies marked"


def t4_flags():
    stats = client.get("/api/stats").get_json()
    for key, exp_set in (
        ("large_files", EXP["large_paths"]),
        ("old_files", EXP["old_paths"]),
        ("junk_files", EXP["junk_paths"]),
    ):
        assert stats[key] == len(exp_set), f"{key}: expected {len(exp_set)}, got {stats[key]}"
    for col, exp_key in (("is_large", "large_paths"), ("is_old", "old_paths"), ("is_junk", "junk_paths")):
        paths = {row[0] for row in db_query(f"SELECT path FROM files WHERE {col} = 1")}
        assert paths == EXP[exp_key], f"{col} set mismatch: {sorted(paths ^ EXP[exp_key])}"
    return (f"{len(EXP['large_paths'])} large, {len(EXP['old_paths'])} old, "
            f"{len(EXP['junk_paths'])} junk")


def t5_trash():
    rows = db_query("SELECT id, path, size FROM files WHERE is_duplicate = 1 OR is_junk = 1")
    freed_expected = sum(row[2] for row in rows)
    assert freed_expected == EXP["dup_bytes"] + EXP["junk_bytes"], "freed-space math is wrong"
    r = client.post("/trash", data={"ids": [str(row[0]) for row in rows], "next": "/files?f=duplicates"})
    assert r.status_code == 302, f"POST /trash HTTP {r.status_code}, expected 302"
    for _id, path, _size in rows:
        assert not (STORAGE_DIR / path).exists(), f"{path} is still in cloud_storage/"
        assert (TRASH_DIR / path).exists(), f"{path} is missing from cloud_trash/"
    stats = client.get("/api/stats").get_json()
    assert stats["total_files"] == EXP["n_files"] - len(rows), "file count after trash is wrong"
    assert stats["used_bytes"] == EXP["total_size"] - freed_expected, "used space after trash is wrong"
    assert stats["recoverable_bytes"] == 0, "recoverable space should be 0 after cleanup"
    trash_count = db_query("SELECT COUNT(*) FROM trash")[0][0]
    assert trash_count == len(rows), "trash table rows are missing"
    return f"{len(rows)} files trashed, {freed_expected / MB:.2f} MB freed"


def t6_restore():
    row = db_query("SELECT id, orig_path FROM trash WHERE orig_path = 'Backup/old/report.pdf'")
    assert row, "expected Backup/old/report.pdf to be in the trash"
    trash_id, orig_path = row[0]
    manifest = next(f for f in seed.FILES if f[0] == orig_path)
    expected_hash = hashlib.sha256(seed.content_for(manifest[2], manifest[1])).hexdigest()
    r = client.post(f"/restore/{trash_id}")
    assert r.status_code == 302, f"POST /restore HTTP {r.status_code}, expected 302"
    restored = STORAGE_DIR / orig_path
    assert restored.exists(), f"{orig_path} was not returned to its original path"
    assert hash_file(restored) == expected_hash, "restored file hash differs from the original"
    counts = db_query("SELECT (SELECT COUNT(*) FROM trash), (SELECT COUNT(*) FROM files)")[0]
    assert counts[0] == 9 and counts[1] == EXP["n_files"] - 9, \
        f"trash/files counts after restore are wrong: {counts}"
    return f"{orig_path} restored with an identical SHA-256"


if __name__ == "__main__":
    seed.build(force=True)  # reset the sandbox to the known seed state
    cases = [
        (1, "Dashboard opens", t1_dashboard),
        (2, "Scan lists all files with the correct total size", t2_scan),
        (3, "Duplicate groups and extra copies are correct", t3_duplicates),
        (4, "Large, old and junk counts are correct", t4_flags),
        (5, "Moving duplicates and junk to Trash removes them from storage and frees the expected space", t5_trash),
        (6, "A restored file returns to its original path with an identical hash", t6_restore),
    ]
    for num, name, fn in cases:
        check(num, name, fn)

    passed = sum(1 for r in RESULTS if r["status"] == "Pass")
    report = {
        "project": "Cloud Clean",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
        "passed": passed,
        "failed": len(RESULTS) - passed,
        "results": RESULTS,
    }
    out = Path(__file__).resolve().parent / "results.json"
    out.write_text(json.dumps(report, indent=2))
    print(f"\n{passed}/{len(RESULTS)} tests passed — results saved to {out}")
