"""The only place a Firestore client is built (finals w0-staging).

Every client gets its database id from `Settings.firestore_database` (env FIRESTORE_DATABASE), so
staging reads and writes database `finals` while production keeps `(default)`. With the setting
unset the id is `(default)`, which the library treats exactly like no `database` argument.
tests/test_firestore_database.py fails if a client is constructed anywhere else in apps/api.

`database=` overrides the setting for one case only: a script that must read production's own
database whatever the environment says (scripts/seed_emulator.py).
"""

import logging

from google.cloud import firestore

from app.config import get_settings

log = logging.getLogger(__name__)

DEFAULT_DATABASE = "(default)"

_announced: set[tuple[str, str]] = set()


def _resolve(project: str, database: str | None) -> tuple[str | None, str]:
    name = database or get_settings().firestore_database
    key = (project, name)
    if key not in _announced:
        # Once per target: the evidence of which database a running service uses.
        _announced.add(key)
        log.info("firestore_client", extra={"project": project, "database": name})
    return project or None, name


def async_client(project: str, *, database: str | None = None) -> firestore.AsyncClient:
    resolved_project, name = _resolve(project, database)
    return firestore.AsyncClient(project=resolved_project, database=name)


def sync_client(project: str, *, database: str | None = None) -> firestore.Client:
    resolved_project, name = _resolve(project, database)
    return firestore.Client(project=resolved_project, database=name)
