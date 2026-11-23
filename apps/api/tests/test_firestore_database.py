"""FIRESTORE_DATABASE reaches every Firestore client (finals w0-staging).

Unset, every client uses `(default)`, exactly what production runs; set, every client uses that
database. Clients here are real objects built against a local emulator address (anonymous
credentials, no connection until a call is made), so nothing is mocked and nothing leaves the
machine.
"""

import logging
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from app import config, llm
from app.config import Settings
from app.recs.web_search import FirestoreRecCache, FirestoreSearchCalls
from app.store import content_repo, docstore, firestore_client
from app.store.content_repo import FirestoreContentStore
from app.store.docstore import FirestoreDocStore
from app.store.firestore_client import DEFAULT_DATABASE, async_client, sync_client
from app.store.spend_repo import FirestoreSpendStore

API_ROOT = Path(__file__).resolve().parents[1]
FACTORY = API_ROOT / "app" / "store" / "firestore_client.py"
SCANNED_DIRS = ("app", "scripts", "evals", "tests")

STORES: tuple[Callable[[str], Any], ...] = (
    FirestoreDocStore,
    FirestoreContentStore,
    FirestoreSpendStore,
    FirestoreRecCache,
    FirestoreSearchCalls,
)
# Any way of building a client without the factory: a constructor call through the module, a
# direct import of the client classes (so a bare `AsyncClient(` can't hide), or firebase-admin's
# own Firestore client. `firestore.AsyncClient` as a type annotation is fine.
FORBIDDEN = (
    re.compile(r"\bfirestore(?:_v1)?\s*\.\s*(?:Async)?Client\s*\("),
    re.compile(
        r"from\s+google\.cloud\.firestore\S*\s+import\s+[^\n]*\b(?:Async)?Client\b"
        r"|from\s+google\.cloud\.firestore\S*\s+import\s*\([^)]*\b(?:Async)?Client\b"
    ),
    re.compile(r"firebase_admin\.firestore|from\s+firebase_admin\s+import\s+[^\n]*\bfirestore\b"),
)


@pytest.fixture
def local_firestore(monkeypatch: pytest.MonkeyPatch) -> None:
    """A local address makes the library use anonymous credentials; port 9 is never dialled."""
    monkeypatch.setenv("FIRESTORE_EMULATOR_HOST", "127.0.0.1:9")
    config.get_settings.cache_clear()


def use_database(monkeypatch: pytest.MonkeyPatch, name: str | None) -> None:
    if name is not None:
        monkeypatch.setenv("FIRESTORE_DATABASE", name)
    config.get_settings.cache_clear()


def test_database_defaults_to_the_default_database():
    assert Settings(_env_file=None).firestore_database == "(default)" == DEFAULT_DATABASE


def test_database_reads_the_env_var(monkeypatch):
    monkeypatch.setenv("FIRESTORE_DATABASE", " finals ")

    assert Settings(_env_file=None).firestore_database == "finals"


@pytest.mark.parametrize("bad", ["", "   ", "projects/p/databases/finals"])
def test_database_rejects_blank_values_and_resource_paths(monkeypatch, bad):
    monkeypatch.setenv("FIRESTORE_DATABASE", bad)

    with pytest.raises(ValidationError, match="FIRESTORE_DATABASE"):
        Settings(_env_file=None)


@pytest.mark.parametrize("configured", [None, "finals"])
@pytest.mark.parametrize("store_cls", STORES, ids=lambda c: c.__name__)
def test_every_store_uses_the_configured_database(
    local_firestore, monkeypatch, store_cls, configured
):
    use_database(monkeypatch, configured)

    store = store_cls("demo-readlayer")

    assert store._db._database == (configured or "(default)")
    assert store._db.project == "demo-readlayer"


@pytest.mark.parametrize("configured", [None, "finals"])
def test_the_app_singletons_use_the_configured_database(local_firestore, monkeypatch, configured):
    use_database(monkeypatch, configured)
    docstore.set_doc_store(None)
    content_repo.set_content_store(None)
    llm.set_spend_store(None)

    try:
        built = (
            docstore.get_doc_store(),
            content_repo.get_content_store(),
            llm.get_spend_store(),
        )
        names = {store._db._database for store in built}
    finally:
        content_repo.set_content_store(None)
        llm.set_spend_store(None)

    assert names == {configured or "(default)"}


def test_the_default_database_is_what_the_library_uses_with_no_argument(local_firestore):
    from google.cloud.firestore_v1.base_client import DEFAULT_DATABASE as LIBRARY_DEFAULT

    client = sync_client("demo-readlayer")

    assert client._database == LIBRARY_DEFAULT
    assert client._database_string == f"projects/demo-readlayer/databases/{LIBRARY_DEFAULT}"


def test_an_explicit_database_overrides_the_setting(local_firestore, monkeypatch):
    """scripts/seed_emulator.py reads production's own database whatever the env says."""
    use_database(monkeypatch, "finals")

    pinned = async_client("demo-readlayer", database=DEFAULT_DATABASE)

    assert pinned._database == "(default)"
    assert async_client("demo-readlayer")._database == "finals"


def test_the_database_in_use_is_logged_once_per_target(local_firestore, monkeypatch, caplog):
    use_database(monkeypatch, "finals")
    monkeypatch.setattr(firestore_client, "_announced", set())

    with caplog.at_level(logging.INFO, logger=firestore_client.__name__):
        async_client("demo-readlayer")
        async_client("demo-readlayer")

    records = [r for r in caplog.records if r.message == "firestore_client"]
    assert [(r.project, r.database) for r in records] == [("demo-readlayer", "finals")]


def test_no_firestore_client_is_built_outside_the_factory():
    offenders = []
    for folder in SCANNED_DIRS:
        for path in sorted((API_ROOT / folder).rglob("*.py")):
            if path in (FACTORY, Path(__file__).resolve()):
                continue
            text = path.read_text(encoding="utf-8")
            offenders += [
                f"{path.relative_to(API_ROOT)}: {match.group(0)}"
                for pattern in FORBIDDEN
                for match in pattern.finditer(text)
            ]

    assert offenders == []


@pytest.mark.parametrize(
    "line",
    [
        "db = firestore.Client(project=PROJECT)",
        "db = firestore.AsyncClient()",
        "db = firestore_v1.AsyncClient(project=p)",
        "from google.cloud.firestore import AsyncClient",
        "from google.cloud.firestore_v1 import Client as C",
        "from google.cloud.firestore_v1.async_client import AsyncClient",
        "from google.cloud.firestore import (\n    Query,\n    AsyncClient,\n)",
        "from firebase_admin import auth, firestore",
        "db = firebase_admin.firestore.client()",
    ],
)
def test_the_scan_catches_each_way_of_building_a_client(line):
    assert any(pattern.search(line) for pattern in FORBIDDEN)


@pytest.mark.parametrize(
    "line",
    [
        "def emu() -> firestore.AsyncClient:",
        "_db: firestore.AsyncClient | None = None",
        "from google.cloud import firestore",
        "from google.cloud.firestore_v1.base_client import DEFAULT_DATABASE",
        "client = storage.Client(project=p)",
        "async with httpx.AsyncClient(timeout=60) as client:",
    ],
)
def test_the_scan_allows_annotations_and_other_clients(line):
    assert not any(pattern.search(line) for pattern in FORBIDDEN)
