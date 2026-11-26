"""Finding the demo sessions in Chrome profiles (finals stream w2-seed): only the uid, never the
session's tokens."""

import json

from scripts import finals_uids as fu

HOST = "readlayer-sourabh-26--finals-z8iq0tdm.web.app"
UID = "AbCdEfGhIjKlMnOpQrStUvWxYz12"  # 28 characters, as Firebase makes them
ACCESS = "eyJhbGciOiJSUzI1NiJ9.FAKE-ACCESS-TOKEN-0123456789"
REFRESH = "AMf-vBFAKEREFRESHTOKEN0123456789abcdefghijklmnopqrstuvwxyz"


def record(uid: str) -> bytes:
    """Roughly how the Firebase user record sits in Chrome's LevelDB: V8-serialised strings with
    framing bytes around them, the uid key, then the tokens."""
    return (
        b"\x00\x01firebase:authUser:AIza:[DEFAULT]\x6f\x22\x03uid\x22\x1c"
        + uid.encode()
        + b"\x22\x0bisAnonymous\x54\x22\x0eaccessToken\x22\x30"
        + ACCESS.encode()
        + b"\x22\x0crefreshToken\x22\x3a"
        + REFRESH.encode()
    )


def make_chrome(tmp_path, profiles: dict[str, bytes | None]):
    state = {"profile": {"info_cache": {}}}
    for i, (name, blob) in enumerate(profiles.items()):
        d = f"Profile {i + 2}"
        state["profile"]["info_cache"][d] = {"name": name}
        if blob is not None:
            db = tmp_path / d / "IndexedDB" / f"https_{HOST}_0.indexeddb.leveldb"
            db.mkdir(parents=True)
            (db / "000003.log").write_bytes(blob)
            (db / "LOCK").write_bytes(b"")
    (tmp_path / "Local State").write_text(json.dumps(state))
    return tmp_path


def test_only_the_uid_is_extracted():
    found = fu.uids_in(record(UID))
    assert found == [UID]
    assert not any(ACCESS in f or REFRESH in f for f in found)


def test_each_profile_maps_to_its_role(tmp_path, capsys):
    chrome = make_chrome(tmp_path, {
        "Gloss Professional": record("P" * 28),
        "Gloss Student": record("S" * 27 + "1"),
        "Gloss Explorer": None,  # no demo started there yet
        "Your Chrome": record("X" * 28),
    })  # fmt: skip
    out = fu.find(HOST, chrome)
    assert out["professional"] == ("", ["P" * 28])
    assert out["student"] == ("", ["S" * 27 + "1"])
    assert out["self_directed"][1] == [] and "Try the demo" in out["self_directed"][0]
    printed = capsys.readouterr().out + repr(out)
    assert ACCESS not in printed and REFRESH not in printed and "X" * 28 not in printed


def test_a_missing_profile_is_named(tmp_path):
    out = fu.find(HOST, make_chrome(tmp_path, {"Gloss Student": record(UID)}))
    assert out["professional"][0] == 'no Chrome profile named "Gloss Professional"'


def test_the_live_folder_is_never_touched(tmp_path):
    chrome = make_chrome(tmp_path, {"Gloss Student": record(UID)})
    db = fu.origin_dir(chrome / "Profile 2", HOST)
    before = {p.name: p.read_bytes() for p in db.iterdir()}
    fu.read_store(db)
    assert {p.name: p.read_bytes() for p in db.iterdir()} == before


def test_masked_uids_hide_the_middle():
    assert fu.masked(UID) == "AbCd…z12" and fu.masked("short") == "…"
