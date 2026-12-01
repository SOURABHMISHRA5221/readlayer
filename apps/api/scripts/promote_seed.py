"""Copy the demo templates and warm caches from staging into production (finals w5-promote).

    cd apps/api   (P = uv run python -m scripts.promote_seed)
    P                                               # dry run: counts per prefix, writes nothing
    P --only demo_templates                         # dry run for some prefixes only
    P --apply --expect N --manifest ~/readlayer-backups/promote_seed-<UTC>.txt [--only ...]

Copy-if-absent from Firestore database `finals` into `(default)`, project readlayer-sourabh-26, for
an allow-list of top-level collections only (w5-prod-plan §4, §10 step 6; Sourabh's yes, 2 Dec):
`demo_templates` (each meta and its live build), `explanations`, `reasoning_preread`,
`reasoning_why`, `recheck_points`. Never `users/`, `ops/` or anything else; never overwrites or
merges a document that exists in production, and never brings back an explanation a reader
reported wrong there (its key is in production's `explanation_reports`, read only to skip it);
values are copied exactly as read (timestamps stay
timestamps; the app shifts template times at copy time, not this script). No model is called.

The core (`plan_copy`, `scan_user_data`, `apply_plan`) takes two stores and reads no environment;
every guard is in `main()`: the project and both database ids are constants checked against the
clients actually built, the emulator and service-account keys are refused, and `--apply` needs the
live to-copy total as `--expect` plus a manifest path outside the repo. Each batch is one
transaction that re-reads its paths and stops the run if any now exists, and the manifest gets a
batch's paths only after that batch committed, so rollback (w5-prod-plan §9) deletes exactly what
this script wrote.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import re
import sys
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol, TextIO

from app.store.docstore import Doc, DocStore, FirestoreDocStore, Txn
from app.store.explain_repo import CACHE as EXPLANATIONS
from app.store.explain_repo import REPORTS
from app.store.firestore_client import async_client
from scripts.finals_store import CaptureStore, GuardError

PROJECT = "readlayer-sourabh-26"
SOURCE = "finals"
DEST = "(default)"
TEMPLATES = "demo_templates"
CACHES = (EXPLANATIONS, "reasoning_preread", "reasoning_why", "recheck_points")
ALLOWED = (TEMPLATES, *CACHES)
BATCH = 50  # docs per transaction: small, well under Firestore's 500 writes
REPO_ROOT = Path(__file__).resolve().parents[3]
MAX_PROBLEMS = 20

# ---------------------------------------------------------------- stores


class SeedStore(DocStore, Protocol):
    async def collections(self, path: str | None = None) -> list[str]:
        """Subcollection ids of the doc at `path`, or the top-level collection ids for None."""
        ...


class PinnedDocStore(FirestoreDocStore):
    """A FirestoreDocStore on one named database, whatever FIRESTORE_DATABASE says. It does not
    call FirestoreDocStore.__init__, which would first build a client on the configured
    database."""

    def __init__(self, project: str, database: str) -> None:
        self._db = async_client(project, database=database)

    @property
    def project(self) -> str:
        return str(self._db.project)

    @property
    def database(self) -> str:
        return str(self._db._database)

    @property
    def emulated(self) -> bool:
        return bool(getattr(self._db, "_emulator_host", None))

    async def collections(self, path: str | None = None) -> list[str]:
        parent = self._db if path is None else self._db.document(path)
        return sorted([c.id async for c in parent.collections()])


# ---------------------------------------------------------------- plan


class DestinationChanged(RuntimeError):  # noqa: N818  (not a ValueError: never retried)
    """A doc this run was about to create exists in the destination now."""


@dataclass
class PrefixPlan:
    prefix: str
    batches: list[list[tuple[str, Doc]]] = field(default_factory=list)
    present: int = 0
    skipped: int = 0
    notes: list[str] = field(default_factory=list)

    @property
    def to_copy(self) -> int:
        return sum(len(b) for b in self.batches)

    def docs(self) -> Iterable[tuple[str, Doc]]:
        for batch in self.batches:
            yield from batch


def _chunks(items: list[tuple[str, Doc]]) -> list[list[tuple[str, Doc]]]:
    return [items[i : i + BATCH] for i in range(0, len(items), BATCH)]


async def _reported_keys(dst: SeedStore) -> set[str]:
    """Cache keys a reader flagged "This is wrong" in the destination: evict_to_review deleted
    them there on purpose, so copy-if-absent must not bring them back past the review queue.
    The queue holds no user identifier (explain_repo docstring); it is only read."""
    return {str(d["key"]) for _, d in await dst.list(REPORTS) if d.get("key")}


async def _plan_cache(src: SeedStore, dst: SeedStore, prefix: str) -> PrefixPlan:
    have = {i for i, _ in await dst.list(prefix)}
    reported = await _reported_keys(dst) if prefix == EXPLANATIONS else set()
    rows = await src.list(prefix)
    out = PrefixPlan(prefix, present=sum(i in have for i, _ in rows))
    absent = [(i, d) for i, d in rows if i not in have]
    out.batches = _chunks([(f"{prefix}/{i}", d) for i, d in absent if i not in reported])
    if dropped := sorted(i for i, _ in absent if i in reported):
        out.skipped += len(dropped)
        out.notes.append(
            f"{len(dropped)} skipped: reported wrong in the destination ({REPORTS}): "
            + ", ".join(dropped[:5])
            + (" …" if len(dropped) > 5 else "")
        )
    elif prefix == EXPLANATIONS:
        out.notes.append(
            f"none of them reported wrong in the destination ({len(reported)} reports)"
        )
    return out


async def _plan_templates(src: SeedStore, dst: SeedStore) -> PrefixPlan:
    out = PrefixPlan(TEMPLATES)
    for name, meta in await src.list(TEMPLATES):
        meta_path, build = f"{TEMPLATES}/{name}", meta.get("build")
        subs = await src.collections(meta_path)
        for stale in (s for s in subs if s != build):
            n = len(await src.list(f"{meta_path}/{stale}"))
            out.skipped += n
            out.notes.append(f"{name}: skipped stale build {stale} ({n} docs)")
        if not build or build not in subs:
            out.skipped += 1
            out.notes.append(f"{name}: skipped, meta names no stored build ({build!r})")
            continue
        coll = f"{meta_path}/{build}"
        rows = await src.list(coll)
        have = {i for i, _ in await dst.list(coll)}
        n_have = sum(i in have for i, _ in rows)
        if await dst.get(meta_path) is not None:
            # Never mix builds: a template already in the destination is left whole.
            out.present += 1 + n_have
            out.skipped += len(rows) - n_have
            out.notes.append(
                f"{name}: present (meta + {n_have} of {len(rows)} docs of build {build}), untouched"
            )
            continue
        out.present += n_have
        missing = [(f"{coll}/{i}", d) for i, d in rows if i not in have]
        out.batches += _chunks(missing)
        out.batches.append([(meta_path, meta)])  # alone, after every build batch committed
        out.notes.append(
            f"{name}: meta + {len(missing)} of {len(rows)} docs to copy (build {build})"
        )
    return out


async def plan_copy(src: SeedStore, dst: SeedStore, prefixes: Sequence[str]) -> list[PrefixPlan]:
    """What a run would write, read-only: per selected prefix, in ALLOWED order."""
    plans = []
    for prefix in (p for p in ALLOWED if p in prefixes):
        if prefix == TEMPLATES:
            plans.append(await _plan_templates(src, dst))
        else:
            plans.append(await _plan_cache(src, dst, prefix))
    return plans


# ---------------------------------------------------------------- user-data check

USER_KEYS = frozenset(
    {
        "uid",
        "user",
        "user_id",
        "userid",
        "uid_hash",
        "email",
        "owner",
        "visitor",
        "token",
        "id_token",
        "access_token",
        "refresh_token",
        "phone",
        "display_name",
        "displayname",
    }
)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
UID_SHAPE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z0-9]{28}(?![A-Za-z0-9])")
SYNTHETIC = ("demo-template-", "demo-visitor-")
SCALARS = (type(None), bool, int, float, str, bytes, datetime)


def _string_problem(text: str) -> str | None:
    if EMAIL.search(text):
        return "an email address"
    for m in UID_SHAPE.finditer(text):
        s = m.group(0)
        if (
            any(c.isupper() for c in s)
            and any(c.islower() for c in s)
            and any(c.isdigit() for c in s)
        ):
            return "a Firebase-uid-shaped string"
    if "users/" in text:
        return "a users/ path"
    if any(s in text for s in SYNTHETIC):
        return "a synthetic demo uid"
    return None


def _walk(where: str, value: Any, problems: list[str]) -> None:
    if isinstance(value, dict):
        for k, v in value.items():
            key = str(k)
            if key.lower() in USER_KEYS:
                problems.append(f"{where}: user field {key!r}")
            elif why := _string_problem(key):
                problems.append(f"{where}: key is {why}")
            _walk(f"{where}.{key}", v, problems)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            _walk(f"{where}[{i}]", v, problems)
    elif isinstance(value, str):
        if why := _string_problem(value):
            problems.append(f"{where}: value is {why}")
    elif not isinstance(value, SCALARS):
        problems.append(f"{where}: unsupported type {type(value).__name__}")


def scan_user_data(docs: Iterable[tuple[str, Doc]]) -> list[str]:
    """Anything in the docs to copy that looks like a reader's data (the caches and the
    synthetic templates should hold none), or a type that would not copy faithfully."""
    problems: list[str] = []
    for path, doc in docs:
        if why := _string_problem(path):
            problems.append(f"{path}: id is {why}")
        _walk(path, doc, problems)
    return problems


# ---------------------------------------------------------------- apply


class Manifest:
    """Committed paths, one per line, flushed per batch; the in-flight batch of a failed run
    goes under an `# uncertain` header. `sync`: fsync each write (a real file)."""

    def __init__(self, out: TextIO, sync: bool = False) -> None:
        self.out, self.sync = out, sync

    def _write(self, lines: Iterable[str]) -> None:
        self.out.write("".join(f"{line}\n" for line in lines))
        self.out.flush()
        if self.sync:
            os.fsync(self.out.fileno())

    def header(self) -> None:
        at = f"{datetime.now(UTC):%Y-%m-%dT%H:%M:%SZ}"
        self._write([f"# promote_seed {SOURCE} -> {DEST} · {PROJECT} · {at}"])

    def committed(self, paths: Sequence[str]) -> None:
        self._write(paths)

    def uncertain(self, paths: Sequence[str]) -> None:
        self._write(
            ["# uncertain: in-flight batch when the run stopped; check before deleting", *paths]
        )


async def _write_batch(store: CaptureStore, batch: list[tuple[str, Doc]]) -> None:
    paths = [p for p, _ in batch]

    async def body(t: Txn) -> None:
        found = await t.get_all(paths)
        if taken := [p for p in paths if found.get(p) is not None]:
            raise DestinationChanged(f"now in the destination: {', '.join(taken[:5])}")
        for path, doc in batch:
            t.set(path, doc)

    await store.run(body)


async def apply_plan(
    dst: DocStore,
    plans: Sequence[PrefixPlan],
    manifest: Manifest,
    say: Callable[[str], None] = print,
) -> dict[str, int]:
    """Write every batch in order, each one transaction that creates only absent docs. Returns
    the committed count per prefix; raises (after recording the in-flight batch) on any error."""
    selected = [p.prefix for p in plans]
    store = CaptureStore(dst, selected, send=True)
    done = {p.prefix: 0 for p in plans}
    manifest.header()
    for plan in plans:
        for batch in plan.batches:
            paths = [p for p, _ in batch]
            try:
                await _write_batch(store, batch)
            except BaseException:
                manifest.uncertain(paths)
                raise
            manifest.committed(paths)
            done[plan.prefix] += len(batch)
            say(f"  {plan.prefix} {done[plan.prefix]}/{plan.to_copy}")
    return done


# ---------------------------------------------------------------- CLI


def _report(plans: Sequence[PrefixPlan], say: Callable[[str], None]) -> int:
    say(f"{'prefix':<20}{'to copy':>9}{'present':>9}{'skipped':>9}")
    for p in plans:
        say(f"{p.prefix:<20}{p.to_copy:>9}{p.present:>9}{p.skipped:>9}")
        for note in p.notes:
            say(f"  {note}")
    total = sum(p.to_copy for p in plans)
    say(f"total to copy: {total}")
    return total


def _manifest_path(raw: str) -> Path:
    path = Path(raw).expanduser().resolve()
    if path == REPO_ROOT or REPO_ROOT in path.parents:
        raise GuardError(f"refusing: --manifest must be outside the repo checkout ({REPO_ROOT})")
    if path.exists():
        raise GuardError(f"refusing: --manifest {path} already exists")
    if not path.parent.is_dir():
        raise GuardError(f"refusing: --manifest folder {path.parent} does not exist")
    return path


def _check_credentials(default_credentials: Callable[[], tuple[Any, Any]]) -> None:
    from google.auth.exceptions import DefaultCredentialsError
    from google.oauth2 import service_account

    try:
        creds, _ = default_credentials()
    except DefaultCredentialsError as exc:
        raise GuardError(
            "refusing: no application default credentials (ask Sourabh to log in)"
        ) from exc
    if isinstance(creds, service_account.Credentials):
        raise GuardError(
            "refusing: the credentials are a service-account key; this project uses the readlayer "
            "user ADC only (check GOOGLE_APPLICATION_CREDENTIALS)"
        )


def _check_store(store: Any, database: str) -> None:
    if store.project != PROJECT or store.database != database or store.emulated:
        raise GuardError(
            f"refusing: client is {store.project}/{store.database}"
            f"{' (emulator)' if store.emulated else ''}, expected {PROJECT}/{database}"
        )


def _parse(argv: Sequence[str] | None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="scripts.promote_seed", description=__doc__.split("\n\n")[0])
    ap.add_argument(
        "--only", default=",".join(ALLOWED), help="comma-separated subset of " + ",".join(ALLOWED)
    )
    ap.add_argument("--apply", action="store_true", help="write (needs --expect and --manifest)")
    ap.add_argument("--expect", type=int, help="the live to-copy total the dry run printed")
    ap.add_argument("--manifest", help="file for the written paths (new, outside the repo)")
    return ap.parse_args(argv)


async def run(
    argv: Sequence[str] | None = None,
    *,
    make_store: Callable[[str, str], Any] = PinnedDocStore,
    default_credentials: Callable[[], tuple[Any, Any]] | None = None,
    environ: Mapping[str, str] = os.environ,
    say: Callable[[str], None] = print,
) -> int:
    """The guarded entry point: 0 done, 1 refused by a check on the data, 2 a guard refused."""
    args = _parse(argv)
    try:
        prefixes = [p.strip() for p in args.only.split(",") if p.strip()]
        if not prefixes or any(p not in ALLOWED for p in prefixes):
            raise GuardError(f"refusing: --only must name some of {ALLOWED}, got {args.only!r}")
        manifest_path = None
        if args.apply:
            if args.expect is None or not args.manifest:
                raise GuardError("refusing: --apply needs --expect N and --manifest PATH")
            manifest_path = _manifest_path(args.manifest)
        if environ.get("FIRESTORE_EMULATOR_HOST"):
            raise GuardError("refusing: FIRESTORE_EMULATOR_HOST is set")
        if default_credentials is None:
            import google.auth

            default_credentials = google.auth.default
        _check_credentials(default_credentials)
        if SOURCE == DEST:
            raise GuardError("refusing: source and destination are the same database")
        src, dst = make_store(PROJECT, SOURCE), make_store(PROJECT, DEST)
        _check_store(src, SOURCE)
        _check_store(dst, DEST)
    except GuardError as exc:
        say(str(exc))
        return 2

    mode = "APPLY" if args.apply else "DRY RUN (nothing is written)"
    say(f"promote_seed · {PROJECT} · {SOURCE} -> {DEST} · {mode}")
    others = [c for c in await src.collections() if c not in ALLOWED]
    say(f"not copied (outside the allow-list): {', '.join(others) or '-'}")
    plans = await plan_copy(src, dst, prefixes)
    total = _report(plans, say)
    if problems := scan_user_data(d for p in plans for d in p.docs()):
        say(f"STOP: {len(problems)} doc field(s) look like user data or would not copy exactly:")
        for line in problems[:MAX_PROBLEMS]:
            say(f"  {line}")
        return 1
    say("user-data check: clean")
    if not args.apply:
        only = "" if prefixes == list(ALLOWED) else f" --only {','.join(prefixes)}"
        say(f"apply with: --apply --expect {total} --manifest <new file outside the repo>{only}")
        return 0
    if total != args.expect:
        say(f"refusing: the live to-copy total is {total}, not --expect {args.expect}")
        return 2
    if total == 0:
        say("nothing to copy")
        return 0
    assert manifest_path is not None
    with manifest_path.open("x", encoding="utf-8") as out:
        try:
            done = await apply_plan(dst, plans, Manifest(out, sync=True), say)
        except Exception as exc:
            say(f"STOPPED: {type(exc).__name__}: {exc}")
            say(f"manifest (committed paths, then the uncertain batch): {manifest_path}")
            say("recover with a fresh dry run and a new --expect")
            return 1
    say(f"done: {done}; manifest {manifest_path}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    return asyncio.run(run(argv))


if __name__ == "__main__":
    sys.exit(main())
