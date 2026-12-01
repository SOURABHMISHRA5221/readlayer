"""promote_seed (finals w5-promote): copy-if-absent from `finals` into `(default)` for an
allow-list, on two in-memory stores (an emulator test at the end). No real database is touched."""

from __future__ import annotations

import ast
import io
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from google.api_core.exceptions import Aborted
from google.oauth2 import credentials as user_credentials
from google.oauth2 import service_account

from app.store.docstore import Doc, InMemoryDocStore, retry_contention
from scripts import promote_seed as ps
from scripts.finals_store import CaptureStore, GuardError

T0 = datetime(2026, 11, 24, 14, 53, 57, 759497, tzinfo=UTC)
T1 = datetime(2026, 11, 27, 14, 54, 17, 558886, tzinfo=UTC)


class Store(InMemoryDocStore):
    """InMemoryDocStore plus the two things the script asks of a pinned store."""

    def __init__(self, project: str = ps.PROJECT, database: str = "x", emulated: bool = False):
        super().__init__()
        self.project, self.database, self.emulated = project, database, emulated
        self.reads = 0

    async def list(self, collection: str) -> list[tuple[str, Doc]]:
        self.reads += 1
        return await super().list(collection)

    async def collections(self, path: str | None = None) -> list[str]:
        if path is None:
            return sorted({p.split("/")[0] for p in self.docs})
        rest = [p[len(path) + 1 :].split("/") for p in self.docs if p.startswith(path + "/")]
        return sorted({r[0] for r in rest if len(r) >= 2})


def profile() -> Doc:
    return {
        "created_at": T0,
        "rev": 3,
        "is_anonymous": True,
        "consent": {"history": True},
        "knows": {"c_bond_yield": {"a": 2.0, "b": 1.0}},
        "thinks_in": "trading",
        "language": "en",
        "learning_overrides": None,
        "threshold_offset": 0.15,
    }


def event(i: int) -> Doc:
    return {
        "type": "card_open",
        "content_id": "25e4b7ff",
        "paragraph_id": f"p{i}",
        "concept_id": "c_bond_yield",
        "persona": "trader",
        "at": T0,
        "received_at": T1,
        "expire_at": T1,
        "ms": 1200,
        "words": None,
    }


def seed_source(src: Store, n_events: int = 3, build: str = "t1-20261127T145417") -> None:
    src.docs["demo_templates/professional"] = {
        "template": "professional",
        "persona": "trader",
        "build": build,
        "previous": None,
        "anchor": T0,
        "built_at": T1,
        "counts": {"events": n_events},
        "version": "t1",
        "documents": n_events + 1,
    }
    src.docs[f"demo_templates/professional/{build}/_profile"] = profile()
    for i in range(n_events):
        src.docs[f"demo_templates/professional/{build}/events:e{i}"] = event(i)
    src.docs["explanations/k1"] = {
        "span_hash": "ab12",
        "band": 2,
        "created_at": T1,
        "verified": True,
    }
    src.docs["explanations/k2"] = {
        "span_hash": "cd34",
        "models": ["hydrogen", "flash"],
        "cost_usd": 0.0012,
        "grounding": {"ok": True, "spans": [1, 2]},
        "created_at": T1,
    }
    src.docs["reasoning_why/w1"] = {"claim": "Yields rose.", "sentences": [], "created_at": T1}
    src.docs["recheck_points/r-1"] = {"points": [{"q": "Why?"}], "rule": "cg1"}
    src.docs["users/u1"] = {"email": "someone@example.com"}  # never read, never copied
    src.docs["ops/spend/days/2026-12-02"] = {"cost_usd": 1.0}


def stores() -> tuple[Store, Store]:
    src, dst = Store(database=ps.SOURCE), Store(database=ps.DEST)
    seed_source(src)
    return src, dst


async def apply_all(src: Store, dst: Any, prefixes=ps.ALLOWED) -> tuple[dict[str, int], str]:
    plans = await ps.plan_copy(src, dst, prefixes)
    out = io.StringIO()
    done = await ps.apply_plan(dst, plans, ps.Manifest(out), say=lambda _: None)
    return done, out.getvalue()


def counts(plans: list[ps.PrefixPlan]) -> dict[str, tuple[int, int, int]]:
    return {p.prefix: (p.to_copy, p.present, p.skipped) for p in plans}


# ---------------------------------------------------------------- plan and copy


async def test_the_dry_run_counts_each_prefix_and_writes_nothing():
    src, dst = stores()
    dst.docs["explanations/k1"] = {"span_hash": "old"}
    before = dict(src.docs)

    plans = await ps.plan_copy(src, dst, ps.ALLOWED)

    assert counts(plans) == {
        "demo_templates": (5, 0, 0),  # meta + profile + 3 events
        "explanations": (1, 1, 0),
        "reasoning_preread": (0, 0, 0),
        "reasoning_why": (1, 0, 0),
        "recheck_points": (1, 0, 0),
    }
    assert plans[0].notes == ["professional: meta + 4 of 4 docs to copy (build t1-20261127T145417)"]
    assert src.docs == before and src.written == set()
    assert dst.docs == {"explanations/k1": {"span_hash": "old"}} and dst.written == set()


async def test_absent_docs_copy_with_identical_values_and_types():
    src, dst = stores()

    done, _ = await apply_all(src, dst)

    assert done == {
        "demo_templates": 5,
        "explanations": 2,
        "reasoning_preread": 0,
        "reasoning_why": 1,
        "recheck_points": 1,
    }
    for path, doc in src.docs.items():
        if path.startswith(("users/", "ops/")):
            assert path not in dst.docs
            continue
        assert dst.docs[path] == doc
    copied = dst.docs["demo_templates/professional/t1-20261127T145417/events:e0"]["received_at"]
    assert type(copied) is datetime and copied.tzinfo is not None and copied == T1
    assert dst.docs["explanations/k2"]["grounding"] == {"ok": True, "spans": [1, 2]}
    assert dst.docs["demo_templates/professional"]["previous"] is None


async def test_an_existing_destination_doc_is_never_overwritten_or_merged():
    src, dst = stores()
    dst.docs["explanations/k2"] = {"span_hash": "prod", "created_at": T0}

    plans = await ps.plan_copy(src, dst, ["explanations"])
    await ps.apply_plan(dst, plans, ps.Manifest(io.StringIO()), say=lambda _: None)

    assert counts(plans) == {"explanations": (1, 1, 0)}
    assert dst.docs["explanations/k2"] == {"span_hash": "prod", "created_at": T0}
    assert dst.docs["explanations/k1"] == src.docs["explanations/k1"]


async def test_a_card_reported_wrong_in_the_destination_is_not_brought_back():
    """evict_to_review deleted it in production and queued it for review: absent on purpose."""
    src, dst = stores()
    report = {"key": "k2", "entry": {"span_hash": "cd34"}, "reported_at": T0}
    dst.docs["explanation_reports/rep-1"] = report

    plans = await ps.plan_copy(src, dst, ["explanations"])
    await ps.apply_plan(dst, plans, ps.Manifest(io.StringIO()), say=lambda _: None)

    assert counts(plans) == {"explanations": (1, 0, 1)}
    assert plans[0].notes == [
        "1 skipped: reported wrong in the destination (explanation_reports): k2"
    ]
    assert "explanations/k2" not in dst.docs and "explanations/k1" in dst.docs
    assert dst.docs["explanation_reports/rep-1"] == report


async def test_the_explanations_plan_says_when_no_copied_card_was_reported():
    src, dst = stores()
    dst.docs["explanation_reports/rep-1"] = {"key": "other", "reported_at": T0}

    plans = await ps.plan_copy(src, dst, ["explanations"])

    assert counts(plans) == {"explanations": (2, 0, 0)}
    assert plans[0].notes == ["none of them reported wrong in the destination (1 reports)"]


async def test_a_template_already_in_the_destination_is_left_whole():
    src, dst = stores()
    build = "t1-20261127T145417"
    dst.docs["demo_templates/professional"] = {"build": "t0-old"}
    dst.docs[f"demo_templates/professional/{build}/_profile"] = {"x": 1}

    plans = await ps.plan_copy(src, dst, [ps.TEMPLATES])
    await ps.apply_plan(dst, plans, ps.Manifest(io.StringIO()), say=lambda _: None)

    assert counts(plans) == {"demo_templates": (0, 2, 3)}
    assert plans[0].notes == [
        f"professional: present (meta + 1 of 4 docs of build {build}), untouched"
    ]
    assert dst.docs["demo_templates/professional"] == {"build": "t0-old"}
    assert dst.written == set()


async def test_a_stale_build_is_skipped_and_a_partial_run_copies_only_what_is_missing():
    src, dst = stores()
    build = "t1-20261127T145417"
    src.docs["demo_templates/professional/t0-old/_profile"] = {"stale": True}
    dst.docs[f"demo_templates/professional/{build}/_profile"] = profile()  # an earlier, aborted run

    plans = await ps.plan_copy(src, dst, [ps.TEMPLATES])
    _, manifest = await apply_all(src, dst, [ps.TEMPLATES])

    assert counts(plans) == {"demo_templates": (4, 1, 1)}
    assert "professional: skipped stale build t0-old (1 docs)" in plans[0].notes
    assert "professional: meta + 3 of 4 docs to copy" in plans[0].notes[-1]
    assert "demo_templates/professional/t0-old/_profile" not in dst.docs
    assert manifest.splitlines()[-1] == "demo_templates/professional"


async def test_a_meta_naming_no_stored_build_is_skipped():
    src, dst = Store(), Store()
    src.docs["demo_templates/student"] = {"build": "t1-missing"}

    plans = await ps.plan_copy(src, dst, [ps.TEMPLATES])

    assert counts(plans) == {"demo_templates": (0, 0, 1)}


async def test_batches_are_small_and_each_meta_comes_alone_after_its_build():
    src, dst = Store(), Store()
    seed_source(src, n_events=120)
    seed_source_two = {
        "demo_templates/student": {"build": "b2"},
        **{f"demo_templates/student/b2/events:e{i}": {"i": i} for i in range(7)},
    }
    src.docs.update(seed_source_two)

    plans = await ps.plan_copy(src, dst, [ps.TEMPLATES])
    batches = plans[0].batches

    assert all(1 <= len(b) <= ps.BATCH for b in batches)
    order = [p for b in batches for p, _ in b]
    for name, build in (("professional", "t1-20261127T145417"), ("student", "b2")):
        meta = f"demo_templates/{name}"
        meta_batch = next(b for b in batches if b[0][0] == meta)
        assert len(meta_batch) == 1
        last_build_doc = max(i for i, p in enumerate(order) if p.startswith(f"{meta}/{build}/"))
        assert order.index(meta) > last_build_doc


# ---------------------------------------------------------------- apply: aborts and the manifest


async def test_a_doc_appearing_mid_run_stops_it_without_overwriting():
    src, dst = stores()
    plans = await ps.plan_copy(src, dst, ps.ALLOWED)
    dst.docs["reasoning_why/w1"] = {"claim": "written by prod meanwhile"}  # after the plan
    out = io.StringIO()

    with pytest.raises(ps.DestinationChanged, match="reasoning_why/w1"):
        await ps.apply_plan(dst, plans, ps.Manifest(out), say=lambda _: None)

    assert dst.docs["reasoning_why/w1"] == {"claim": "written by prod meanwhile"}
    assert "recheck_points/r-1" not in dst.docs  # the run stopped
    lines = out.getvalue().splitlines()
    cut = lines.index("# uncertain: in-flight batch when the run stopped; check before deleting")
    committed, uncertain = lines[1:cut], lines[cut + 1 :]
    assert uncertain == ["reasoning_why/w1"]
    assert set(committed) == {p for p in dst.docs if p != "reasoning_why/w1"}


class ContendedStore(Store):
    """Like FirestoreDocStore.run: commit contention on the first attempt, then a retry. While the
    first attempt fails, production writes one of the batch's docs."""

    def __init__(self, sneak: str) -> None:
        super().__init__(database=ps.DEST)
        self.sneak, self.attempts = sneak, 0

    async def run(self, body):
        async def attempt():
            self.attempts += 1
            if self.attempts == 1:
                self.docs[self.sneak] = {"by": "prod"}
                raise ValueError("Failed to commit transaction in 5 attempts")
            return await InMemoryDocStore.run(self, body)

        return await retry_contention(attempt)


async def test_a_contended_batch_whose_retry_aborts_is_not_recorded_as_committed():
    src = Store(database=ps.SOURCE)
    seed_source(src)
    dst = ContendedStore("explanations/k2")
    plans = await ps.plan_copy(src, dst, ["explanations"])
    out = io.StringIO()

    with pytest.raises(ps.DestinationChanged):
        await ps.apply_plan(dst, plans, ps.Manifest(out), say=lambda _: None)

    assert dst.attempts == 2  # retried once for contention, never again for the abort
    lines = out.getvalue().splitlines()
    assert lines[1].startswith("# uncertain")  # nothing recorded as committed
    assert lines[2:] == ["explanations/k1", "explanations/k2"]
    assert dst.docs == {"explanations/k2": {"by": "prod"}}


async def test_the_abort_is_not_mistaken_for_contention():
    calls = 0

    async def attempt():
        nonlocal calls
        calls += 1
        raise ps.DestinationChanged("now in the destination: x")

    with pytest.raises(ps.DestinationChanged):
        await retry_contention(attempt)
    assert calls == 1 and not issubclass(ps.DestinationChanged, (ValueError, Aborted))


async def test_the_manifest_holds_exactly_the_committed_paths_in_write_order():
    src, dst = stores()

    _, manifest = await apply_all(src, dst)

    lines = manifest.splitlines()
    assert lines[0].startswith("# promote_seed finals -> (default) · readlayer-sourabh-26 · ")
    paths = lines[1:]
    assert len(paths) == len(set(paths)) == len(dst.docs) == 9
    assert paths.index("demo_templates/professional") > max(
        i for i, p in enumerate(paths) if p.startswith("demo_templates/professional/")
    )
    assert paths[-1] == "recheck_points/r-1"


async def test_writes_outside_the_selected_prefixes_are_refused_by_the_guard():
    dst = Store()
    bogus = ps.PrefixPlan("explanations", batches=[[("demo_templates/student", {"x": 1})]])

    with pytest.raises(GuardError, match="outside"):
        await ps.apply_plan(dst, [bogus], ps.Manifest(io.StringIO()), say=lambda _: None)
    for path in ("users/u1", "ops/spend/days/2026-12-02"):
        bogus = ps.PrefixPlan("explanations", batches=[[(path, {"x": 1})]])
        with pytest.raises(GuardError):
            await ps.apply_plan(dst, [bogus], ps.Manifest(io.StringIO()), say=lambda _: None)
    assert dst.docs == {}
    with pytest.raises(GuardError):
        CaptureStore(dst, ps.ALLOWED, send=True).check("users/u1/knows/c_x")


# ---------------------------------------------------------------- user-data check


def test_the_user_data_check_passes_the_real_shapes():
    src, _ = stores()
    docs = [(p, d) for p, d in src.docs.items() if not p.startswith(("users/", "ops/"))]
    docs.append(
        ("reasoning_preread/25e4b7ff", {"questions": ["Why now?"], "fingerprint": "f" * 40})
    )

    assert ps.scan_user_data(docs) == []


@pytest.mark.parametrize(
    ("path", "doc", "found"),
    [
        ("explanations/k", {"uid": "x"}, "user field 'uid'"),
        ("explanations/k", {"meta": {"User_Id": "x"}}, "user field 'User_Id'"),
        ("explanations/k", {"uid_hash": "0123abcd"}, "user field 'uid_hash'"),
        ("explanations/k", {"note": "mail me at a.b@example.com"}, "an email address"),
        ("explanations/k", {"by": "Xq3vT9aLmP0sWc7YbN2eRk5uHj1o"}, "Firebase-uid-shaped"),
        ("explanations/k", {"src": "users/abc/knows/c_x"}, "a users/ path"),
        (
            "demo_templates/p/b/_profile",
            {"x": ["demo-template-professional"]},
            "synthetic demo uid",
        ),
        ("explanations/k", {"Xq3vT9aLmP0sWc7YbN2eRk5uHj1o": 1}, "key is a Firebase-uid"),
        ("explanations/Xq3vT9aLmP0sWc7YbN2eRk5uHj1o", {}, "id is a Firebase-uid"),
        ("explanations/k", {"ref": object()}, "unsupported type object"),
    ],
)
def test_the_user_data_check_trips_on_each_pattern(path, doc, found):
    problems = ps.scan_user_data([(path, doc)])

    assert len(problems) == 1 and found in problems[0], problems


def test_hex_hashes_and_lowercase_ids_are_not_mistaken_for_uids():
    docs = [
        ("explanations/" + "a1b2c3d4" * 5, {"span_hash": "0f" * 14, "concept": "c_" + "x" * 26})
    ]

    assert ps.scan_user_data(docs) == []


async def test_a_dry_run_with_user_data_stops_and_says_where(tmp_path):
    src, dst = stores()
    src.docs["explanations/k3"] = {"uid": "Xq3vT9aLmP0sWc7YbN2eRk5uHj1o"}
    said: list[str] = []

    code = await ps.run([], **guarded(src, dst, said))

    assert code == 1
    assert any(line.startswith("STOP: ") for line in said)
    assert any("explanations/k3: user field 'uid'" in line for line in said)


# ---------------------------------------------------------------- the guarded entry point


def guarded(src: Store, dst: Store, said: list[str], creds: Any = None) -> dict[str, Any]:
    by_db = {ps.SOURCE: src, ps.DEST: dst}
    user = creds or user_credentials.Credentials(token="t")
    return {
        "make_store": lambda project, database: by_db[database],
        "default_credentials": lambda: (user, ps.PROJECT),
        "environ": {},
        "say": said.append,
    }


async def test_the_dry_run_prints_counts_the_expect_value_and_the_ignored_collections():
    src, dst = stores()
    said: list[str] = []

    code = await ps.run([], **guarded(src, dst, said))

    assert code == 0
    text = "\n".join(said)
    assert "DRY RUN" in text
    assert "not copied (outside the allow-list): ops, users" in text
    assert "total to copy: 9" in text
    assert "apply with: --apply --expect 9 --manifest" in text
    assert dst.docs == {}


async def test_apply_needs_the_live_count_and_writes_the_manifest(tmp_path, monkeypatch):
    monkeypatch.setattr(ps, "REPO_ROOT", tmp_path / "repo")
    src, dst = stores()
    manifest = tmp_path / "written.txt"
    said: list[str] = []

    wrong = await ps.run(
        ["--apply", "--expect", "8", "--manifest", str(manifest)], **guarded(src, dst, said)
    )
    assert wrong == 2 and dst.docs == {} and not manifest.exists()
    assert "refusing: the live to-copy total is 9, not --expect 8" in said

    ok = await ps.run(
        ["--apply", "--expect", "9", "--manifest", str(manifest)], **guarded(src, dst, said)
    )
    assert ok == 0 and len(dst.docs) == 9
    assert manifest.read_text().splitlines()[1:] == list(dst.docs)  # write order

    again = await ps.run(
        ["--apply", "--expect", "0", "--manifest", str(manifest)], **guarded(src, dst, said)
    )
    assert again == 2 and "already exists" in said[-1]


async def test_only_limits_the_prefixes_planned_and_written(tmp_path, monkeypatch):
    monkeypatch.setattr(ps, "REPO_ROOT", tmp_path / "repo")
    src, dst = stores()
    said: list[str] = []

    code = await ps.run(
        ["--only", "explanations", "--apply", "--expect", "2", "--manifest", str(tmp_path / "m")],
        **guarded(src, dst, said),
    )

    assert code == 0
    assert sorted(dst.docs) == ["explanations/k1", "explanations/k2"]


@pytest.mark.parametrize(
    "argv",
    [
        ["--only", "users"],
        ["--only", "explanations,ops"],
        ["--only", ""],
        ["--apply", "--manifest", "/tmp/never-used-promote-seed"],
        ["--apply", "--expect", "9"],
    ],
)
async def test_bad_arguments_refuse_before_any_read(argv):
    src, dst = stores()
    said: list[str] = []

    assert await ps.run(argv, **guarded(src, dst, said)) == 2
    assert said[-1].startswith("refusing:") and src.reads == dst.reads == 0


async def test_a_manifest_inside_the_repo_is_refused():
    src, dst = stores()
    said: list[str] = []
    inside = ps.REPO_ROOT / "apps" / "api" / "promote_seed_written.txt"

    code = await ps.run(
        ["--apply", "--expect", "9", "--manifest", str(inside)], **guarded(src, dst, said)
    )

    assert code == 2 and "outside the repo" in said[-1] and not inside.exists()


async def test_the_emulator_host_is_refused():
    src, dst = stores()
    said: list[str] = []
    kw = guarded(src, dst, said) | {"environ": {"FIRESTORE_EMULATOR_HOST": "127.0.0.1:8085"}}

    assert await ps.run([], **kw) == 2
    assert "FIRESTORE_EMULATOR_HOST" in said[-1] and src.reads == 0


async def test_a_service_account_key_is_refused_without_printing_it():
    src, dst = stores()
    said: list[str] = []
    sa = service_account.Credentials.__new__(service_account.Credentials)

    assert await ps.run([], **guarded(src, dst, said, creds=sa)) == 2
    assert "service-account key" in said[-1] and src.reads == 0


@pytest.mark.parametrize(
    ("which", "project", "database", "emulated"),
    [
        ("src", "other-project", ps.SOURCE, False),
        ("src", ps.PROJECT, "(default)", False),  # source == destination
        ("dst", ps.PROJECT, "finals", False),
        ("dst", ps.PROJECT, "staging", False),
        ("dst", ps.PROJECT, ps.DEST, True),
    ],
)
async def test_clients_on_the_wrong_project_or_database_are_refused(
    which, project, database, emulated
):
    src, dst = stores()
    wrong = Store(project=project, database=database, emulated=emulated)
    said: list[str] = []
    kw = guarded(wrong if which == "src" else src, wrong if which == "dst" else dst, said)

    assert await ps.run([], **kw) == 2
    assert said[-1].startswith("refusing: client is") and src.reads == dst.reads == wrong.reads == 0


def test_the_pinned_store_pins_its_database_whatever_the_setting(monkeypatch):
    monkeypatch.setenv("FIRESTORE_EMULATOR_HOST", "127.0.0.1:9")  # anonymous; never dialled
    monkeypatch.setenv("FIRESTORE_DATABASE", "finals")
    built: list[str | None] = []
    real = ps.async_client

    def spy(project, *, database=None):
        built.append(database)
        return real(project, database=database)

    monkeypatch.setattr(ps, "async_client", spy)

    store = ps.PinnedDocStore("demo-readlayer", "(default)")

    assert built == ["(default)"]  # no unpinned client built first
    assert store.database == "(default)" and store.project == "demo-readlayer"


def test_no_model_code_is_imported():
    tree = ast.parse(Path(ps.__file__).read_text(encoding="utf-8"))
    names = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | {
        n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)
    }

    assert not {
        m for m in names if m.startswith(("app.llm", "litellm", "google.genai", "app.explain"))
    }
    assert "from app import llm" not in Path(ps.__file__).read_text(encoding="utf-8")


# ---------------------------------------------------------------- against the Firestore emulator

EMULATOR = os.environ.get("FIRESTORE_EMULATOR_HOST")


@pytest.mark.emulator
@pytest.mark.skipif(not EMULATOR, reason="Firestore emulator not running (make test-emulator)")
async def test_copy_between_two_databases_of_the_emulator(monkeypatch):
    """The core on two pinned stores of one emulator project: real transactions, a real timestamp
    round trip, an existing doc untouched, and the two databases kept apart."""
    import time

    monkeypatch.setenv("FIRESTORE_EMULATOR_HOST", EMULATOR)
    run_id = time.time_ns()
    src = ps.PinnedDocStore("demo-readlayer", "finals")
    dst = ps.PinnedDocStore("demo-readlayer", "(default)")
    assert (src._db._database, dst._db._database) == ("finals", "(default)")
    prefix = "recheck_points"
    copied, kept = f"{prefix}/emu-{run_id}-a", f"{prefix}/emu-{run_id}-b"
    only_dst = f"explanations/emu-{run_id}-dst"
    doc = {"at": T1, "points": [{"q": "Why?", "n": 2}], "none": None, "f": 0.25}

    async def put(store, path, data):
        async def body(t):
            t.set(path, data)

        await store.run(body)

    await put(src, copied, doc)
    await put(src, kept, {"from": "finals"})
    await put(dst, kept, {"from": "prod"})
    await put(dst, only_dst, {"only": "default"})
    try:
        plans = await ps.plan_copy(src, dst, [prefix])
        ours = ps.PrefixPlan(prefix, batches=[[(p, d) for p, d in plans[0].docs() if p == copied]])
        await ps.apply_plan(dst, [ours], ps.Manifest(io.StringIO()), say=lambda _: None)

        got = await dst.get(copied)
        assert got == doc
        assert isinstance(got["at"], datetime) and got["at"].tzinfo is not None and got["at"] == T1
        assert await dst.get(kept) == {"from": "prod"}
        assert await src.get(only_dst) is None  # (default) only
        assert await src.get(copied) == doc and await src.get(kept) == {"from": "finals"}
    finally:
        for store, paths in ((src, (copied, kept)), (dst, (copied, kept, only_dst))):
            for path in paths:
                await store.delete_tree(path)
