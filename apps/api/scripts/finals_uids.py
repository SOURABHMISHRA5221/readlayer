"""Find the demo session uids in this Mac's Chrome profiles (finals stream w2-seed). Read-only.

The Demo Day readers are anonymous Firebase sessions, one per Chrome profile ("Gloss
Professional", "Gloss Student", "Gloss Explorer"). Firebase keeps the signed-in user in the
profile's IndexedDB for the web app's origin; Chrome stores that as LevelDB files, and the uid
(28 letters and digits) sits in them as plain ASCII next to its `uid` key. Chrome's `Local State`
maps profile names to their directories. Nothing here writes, and no browser is driven.
Only the uid is extracted; the same record's access and refresh tokens are never printed, stored
or logged (callers print a masked uid and its uid_hash).
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
from collections.abc import Mapping
from pathlib import Path

CHROME_DIR = Path.home() / "Library" / "Application Support" / "Google" / "Chrome"
# The profile each intent persona's reader lives in (Sourabh, 2026-11-26).
PROFILES: Mapping[str, str] = {
    "professional": "Gloss Professional",
    "student": "Gloss Student",
    "self_directed": "Gloss Explorer",
}
UID_NEAR_KEY = re.compile(rb"uid.{0,6}?([A-Za-z0-9]{28})(?![A-Za-z0-9])", re.DOTALL)


def profile_dirs(chrome_dir: Path = CHROME_DIR) -> dict[str, Path]:
    """Profile display name → its directory, from Chrome's Local State."""
    state = json.loads((chrome_dir / "Local State").read_text(encoding="utf-8"))
    cache = state.get("profile", {}).get("info_cache", {})
    return {v.get("name", k): chrome_dir / k for k, v in cache.items()}


def origin_dir(profile: Path, web_host: str) -> Path:
    return profile / "IndexedDB" / f"https_{web_host}_0.indexeddb.leveldb"


def uids_in(blob: bytes) -> list[str]:
    """Every distinct uid next to a `uid` key, in the order first seen."""
    return list(dict.fromkeys(m.decode() for m in UID_NEAR_KEY.findall(blob)))


def read_store(path: Path) -> bytes:
    """The LevelDB files' bytes, newest last (the write-ahead .log after the sorted tables),
    read from a private copy (Chrome holds a lock on the live folder). The copy is deleted
    straight after: the same record holds the session's tokens, which nothing here keeps."""
    if not path.is_dir():
        return b""
    with tempfile.TemporaryDirectory(prefix="gloss-uids-") as tmp:
        copy = Path(tmp) / "db"
        shutil.copytree(path, copy, ignore=shutil.ignore_patterns("LOCK"))
        files = sorted(copy.glob("*.ldb")) + sorted(copy.glob("*.log"))
        return b"".join(f.read_bytes() for f in files)


def find(web_host: str, chrome_dir: Path = CHROME_DIR) -> dict[str, tuple[str, list[str]]]:
    """Intent persona → (problem or "", uid candidates). One candidate is the normal case; an
    older session can linger in the files after "End demo", so the caller checks each one."""
    dirs = profile_dirs(chrome_dir)
    out: dict[str, tuple[str, list[str]]] = {}
    for role, name in PROFILES.items():
        if name not in dirs:
            out[role] = (f'no Chrome profile named "{name}"', [])
            continue
        found = uids_in(read_store(origin_dir(dirs[name], web_host)))
        out[role] = ("" if found else f'no demo session in "{name}" yet: Try the demo there', found)
    return out


def masked(uid: str) -> str:
    return f"{uid[:4]}…{uid[-3:]}" if len(uid) > 8 else "…"
