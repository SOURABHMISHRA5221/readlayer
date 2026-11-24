"""Check Grounding inside the explain pipeline, the "Why am I seeing this?" line and the page
coverage count (finals w1-verifier). Real API, in-memory stores, scripted LLM and a scripted
Check Grounding transport. No network."""

import logging
import re

import pytest
from fastapi.testclient import TestClient

from app import config, llm
from app.content import router as read_router
from app.explain import grounding, service
from app.explain.grounding import GroundingUnavailable
from app.graph.loader import get_graph, set_graph
from app.ingest.models import StoredParagraph
from app.main import app
from app.store.content_repo import InMemoryContentStore, set_content_store
from tests.fakes import BG_FAIL, FAIL, GOOD_DRAFT, PASS, ExplainLLM, auth
from tests.test_grounding import Transport, response
from tests.test_scorer import GRAPH, demand, doc

S1 = "Analysts said the yield_curve may invert soon."
S2 = "Rates were 4 per cent."
TEXT = f"{S1} {S2}"
SAYS = GOOD_DRAFT["author_says"]
SUPPORTED = response((SAYS, [0, 1]))
UNSUPPORTED = response((SAYS, [1]))  # a sentence alone, not the whole paragraph
BG_RECORD = response((GOOD_DRAFT["background"], []))  # a glossary supports little of it


@pytest.fixture
def fake(monkeypatch):
    f = ExplainLLM()
    monkeypatch.setattr(llm, "run_with_meta", f)
    return f


@pytest.fixture
def client(fake, spend):
    store = InMemoryContentStore()
    paras = [StoredParagraph(id="p0", text=TEXT, structure=0.0)]
    store.docs["art"] = doc(
        [
            demand("d1", "c_yield_curve"),
            demand("d2", None),
            demand("d3", "c_bond", type_="context"),
            demand("d4", "c_ebitda", type_="term", zipf=2.0),
        ],
        paras,
        content_id="art",
    )
    set_content_store(store)
    read_router.reset_catalog()
    previous = get_graph()
    set_graph(GRAPH)
    service._inflight.clear()
    yield TestClient(app, headers=auth("demo1", anonymous=True))
    set_graph(previous)
    set_content_store(None)
    read_router.reset_catalog()
    grounding.set_transport(None)


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv("GROUNDING_CHECK_ENABLED", "true")
    config.get_settings.cache_clear()
    yield
    config.get_settings.cache_clear()


def ground(*answers) -> Transport:
    """Restatement answers in order; a Background request (facts are glossary lines) always
    gets BG_RECORD, so the two concurrent calls never swap answers."""

    class Routed(Transport):
        async def __call__(self, body: dict) -> dict:
            if body["facts"][0]["factText"] != TEXT:
                self.bodies.append(body)
                return BG_RECORD
            return await super().__call__(body)

    transport = Routed(*answers)
    grounding.set_transport(transport)
    return transport


def restate_bodies(transport: Transport) -> list[dict]:
    return [b for b in transport.bodies if b["facts"][0]["factText"] == TEXT]


def ask(client, persona="newcomer", **target):
    body = {"content_id": "art", **(target or {"demand_id": "d1"})}
    return client.post(f"/v1/explain?persona={persona}", json=body)


def part(docs, name: str) -> dict:
    found = [d for p, d in docs.docs.items() if p.startswith("explanations/") and d["part"] == name]
    assert len(found) == 1
    return found[0]


# ---------------------------------------------------------------- flag off


def test_off_by_default_nothing_is_sent_and_versions_stay_as_production(client, docs):
    transport = ground(SUPPORTED)
    body = ask(client).json()
    assert body["kind"] == "verified" and body["evidence"] == []
    assert transport.bodies == []
    assert service.restate_version() == "restate-v2+verify-v2"
    assert "grounding" not in part(docs, "restatement")
    assert "grounding" not in part(docs, "background")


def test_the_version_carries_the_rule_only_when_on(on):
    assert service.restate_version() == "restate-v2+verify-v2+cg1"
    assert service.background_version() == "explain-v5+verify-background-v1"


def test_turning_it_on_does_not_serve_a_restatement_cached_without_the_check(
    client, fake, docs, monkeypatch
):
    off = ask(client).json()
    monkeypatch.setenv("GROUNDING_CHECK_ENABLED", "true")
    config.get_settings.cache_clear()
    transport = ground(SUPPORTED)
    on_card = ask(client).json()
    config.get_settings.cache_clear()
    assert on_card["id"].split("-")[0] != off["id"].split("-")[0]  # a new restatement entry
    assert on_card["id"].split("-")[1] == off["id"].split("-")[1]  # the same Background
    assert fake.count("restate") == 2 and len(restate_bodies(transport)) == 1


# ---------------------------------------------------------------- flag on: restatement


def test_a_supported_restatement_is_cached_with_its_citations_and_serves_evidence(
    on, client, fake, docs
):
    transport = ground(SUPPORTED)
    first = ask(client).json()
    assert first["kind"] == "verified" and first["evidence"] == [S1]
    sent = restate_bodies(transport)[0]
    assert sent["answerCandidate"] == SAYS
    assert [f["factText"] for f in sent["facts"]] == [TEXT, S1, S2]
    record = part(docs, "restatement")["grounding"]
    assert record["status"] == "passed" and record["evidence"] == [S1]
    assert record["claims"] == [{"text": SAYS, "score": 0.95, "facts": [0, 1]}]

    calls = len(transport.bodies)
    second = ask(client).json()
    assert second["cached"] is True and second["evidence"] == [S1]
    assert len(transport.bodies) == calls and fake.count("restate") == 1


def test_only_content_reaches_check_grounding(on, client):
    transport = ground(SUPPORTED)
    ask(client)
    assert len(transport.bodies) == 2  # the restatement and the Background
    for body in transport.bodies:
        assert set(body) == {"answerCandidate", "facts", "groundingSpec"}
        blob = repr(body)
        assert "demo1" not in blob and "newcomer" not in blob and "@" not in blob
        assert "software" not in blob and "unaware" not in blob  # no frame, no band


def test_an_unsupported_claim_is_regenerated_once_with_the_reason(on, client, fake):
    transport = ground(UNSUPPORTED, SUPPORTED)
    body = ask(client).json()
    assert body["kind"] == "verified" and body["evidence"] == [S1]
    restates = [c for c in fake.calls if c["task"] == "restate"]
    assert len(restates) == 2 and restates[0]["vars"]["feedback"] == "none"
    assert "grounding_unsupported" in restates[1]["vars"]["feedback"]
    assert len(restate_bodies(transport)) == 2


def test_unsupported_twice_means_the_definition_and_no_draft_is_stored(on, client, fake, docs):
    ground(UNSUPPORTED)
    body = ask(client).json()
    assert body["kind"] == "definition" and body["author_says"] is None
    assert body["evidence"] == []
    stored = part(docs, "restatement")
    assert stored["reason"] == "rejected_twice" and stored["author_says"] is None
    assert "grounding" not in stored and SAYS not in repr(stored)
    assert fake.count("verify") == 2  # the judge passed both times: grounding alone rejected


def test_the_judge_still_rejects_what_check_grounding_accepts(on, client, fake):
    ground(SUPPORTED)
    fake.script("verify", [FAIL])
    assert ask(client).json()["kind"] == "definition"


def test_when_the_deterministic_checks_fail_nothing_is_sent(on, client, fake):
    fake.script("restate", [{"author_says": "The curve will invert at 9 per cent."}])
    transport = ground(SUPPORTED)
    assert ask(client).json()["kind"] == "definition"
    assert restate_bodies(transport) == [] and fake.count("verify") == 0


@pytest.mark.parametrize(
    "answer",
    [GroundingUnavailable("http 503"), {"claims": []}],
    ids=["outage", "nothing checked"],
)
def test_unreachable_serves_the_judged_note_but_does_not_cache_it(
    on, client, fake, docs, caplog, answer
):
    ground(answer, SUPPORTED)
    with caplog.at_level(logging.INFO, logger="app.explain.service"):
        first = ask(client).json()
    assert first["kind"] == "verified" and first["author_says"] == SAYS
    assert first["evidence"] == []  # the judge alone decided: no "From the article"
    assert [d for p, d in docs.docs.items() if p.startswith("explanations/")
            and d["part"] == "restatement"] == []  # fmt: skip
    logged = [r for r in caplog.records if getattr(r, "part", None) == "restatement"]
    assert logged[-1].grounding == "unavailable"

    second = ask(client).json()  # the next request gets the full check, then it is cached
    assert second["cached"] is False and second["evidence"] == [S1]
    assert fake.count("restate") == 2
    assert part(docs, "restatement")["grounding"]["status"] == "passed"


def test_evidence_no_longer_in_the_article_is_not_served(on, client, docs):
    ground(SUPPORTED)
    ask(client)
    part(docs, "restatement")["grounding"]["evidence"] = ["A sentence that was edited away."]
    assert ask(client).json()["evidence"] == []


# ---------------------------------------------------------------- flag on: Background


def test_the_background_result_is_recorded_and_never_rejects(on, client, fake, docs):
    transport = ground(SUPPORTED)
    body = ask(client).json()
    assert body["background"] == GOOD_DRAFT["background"]  # unsupported by the glossary, kept
    sent = next(b for b in transport.bodies if b["answerCandidate"] == GOOD_DRAFT["background"])
    facts = [f["factText"] for f in sent["facts"]]
    assert facts == [
        "Yield Curve: Definition of c_yield_curve.",
        "Bond: Definition of c_bond.",
    ]
    record = part(docs, "background")["grounding"]
    assert record["status"] == "recorded"
    assert record["claims"] == [{"supported": False, "score": 0.05}]
    assert "text" not in repr(record["claims"])
    assert fake.count("explain") == 1


def test_the_background_judge_still_decides(on, client, fake):
    ground(SUPPORTED)
    fake.script("verify_background", [BG_FAIL])
    body = ask(client).json()
    assert body["kind"] == "verified" and body["background"] is None


async def test_always_judge_runs_every_layer_so_evals_see_who_caught_what(on, fake, spend):
    from evals.run import inputs_for

    case = {
        "id": "A",
        "span": "yield_curve",
        "paragraph": TEXT,
        "concept": {"label": "Yield curve", "definition": "d"},
    }
    ground(UNSUPPORTED)
    fake.script("verify", [PASS])
    result = await service.verify_restatement(
        inputs_for(case), "The curve will invert.", run=fake, always_judge=True
    )
    assert result.check_reasons and not result.judge_reasons
    assert result.grounding_status == "failed" and len(result.grounding_reasons) == 1
    assert not result.passed


# ---------------------------------------------------------------- why am I seeing this?


def test_every_span_note_comes_with_a_why_line_holding_a_number(client):
    line = ask(client).json()["why"]  # the branches are pinned in tests/test_why.py
    assert "Yield Curve" in line and re.search(r"\b0\.\d\d\b", line)


def test_why_is_per_reader_and_never_stored_or_logged(client, docs, caplog):
    with caplog.at_level(logging.DEBUG):
        lines = {p: ask(client, p).json()["why"] for p in ("newcomer", "trader")}
    assert lines["newcomer"] != lines["trader"]
    stored = repr(dict(docs.docs))
    logged = repr([r.__dict__ for r in caplog.records])
    for line in lines.values():
        assert line and line not in stored and line not in logged
    assert "capped at" not in stored and "we estimate" not in stored


def test_why_survives_a_report_without_reaching_the_review_queue(client, docs):
    card = ask(client).json()
    client.post(
        f"/v1/explain/{card['id']}/report?persona=newcomer",
        json={"event_id": "e1", "content_id": "art", "concept_id": "c_yield_curve"},
    )
    reports = {p: d for p, d in docs.docs.items() if p.startswith("explanation_reports/")}
    assert reports and card["why"] not in repr(reports)


def test_term_and_context_notes_get_their_own_line(client):
    term = ask(client, demand_id="d4").json()["why"]
    assert term.startswith("Ebitda is a less common word.")
    context = ask(client, demand_id="d3").json()["why"]
    assert "Bond" in context and "0." in context


def test_a_paragraph_note_names_its_least_familiar_idea(client):
    line = ask(client, paragraph_id="p0").json()["why"]
    assert line.startswith("The least familiar idea here is ")


# ---------------------------------------------------------------- coverage


def test_coverage_counts_linked_against_extracted_terms(client):
    r = client.get("/v1/explain/coverage?content_id=art&persona=newcomer")
    assert r.status_code == 200
    assert r.json() == {"content_id": "art", "recognised": 3, "found": 4}


def test_coverage_answers_like_explain_for_unknown_or_unreadable_pages(client):
    missing = client.get("/v1/explain/coverage?content_id=nope&persona=newcomer")
    explain = client.post(
        "/v1/explain?persona=newcomer", json={"content_id": "nope", "demand_id": "d1"}
    )
    assert missing.status_code == explain.status_code == 404
    assert missing.json() == explain.json()
    assert client.get("/v1/explain/coverage?content_id=a/b").status_code == 422


def test_coverage_needs_a_signed_in_or_demo_caller():
    assert TestClient(app).get("/v1/explain/coverage?content_id=art").status_code in (401, 403)


# ---------------------------------------------------------------- milestone review fixes


@pytest.mark.parametrize(
    "answer",
    [ValueError("boom"), "not a dict", {"claims": ["not an object"]}],
    ids=["transport raises", "not an object", "malformed claim"],
)
def test_any_grounding_failure_still_serves_the_judged_note(on, client, docs, answer):
    ground(answer)
    body = ask(client)
    assert body.status_code == 200  # never a 500 because the second check broke
    assert body.json()["kind"] == "verified" and body.json()["evidence"] == []
    assert not [d for d in docs.docs.values() if d.get("part") == "restatement"]


def test_a_broken_background_check_never_costs_a_background(on, client, docs):
    class BackgroundBreaks(Transport):
        async def __call__(self, body: dict) -> dict:
            if body["facts"][0]["factText"] != TEXT:
                raise ValueError("boom")
            return SUPPORTED

    grounding.set_transport(BackgroundBreaks(SUPPORTED))
    body = ask(client).json()
    assert body["background"] == GOOD_DRAFT["background"] and body["evidence"] == [S1]
    assert "grounding" not in part(docs, "background")  # judged, cached, nothing recorded


def test_the_judge_going_down_while_grounding_runs_is_the_definition_not_an_error(
    on, client, fake, docs
):
    ground(SUPPORTED)
    fake.script("verify", [llm.LLMUnavailable("down")])
    body = ask(client)
    assert body.status_code == 200 and body.json()["kind"] == "definition"
    assert not [d for d in docs.docs.values() if d.get("part") == "restatement"]


def test_coverage_of_a_private_page_answers_like_explain_for_someone_who_cannot_open_it(client):
    from app.store.content_repo import get_content_store

    store = get_content_store()
    store.docs["priv"] = store.docs["art"].model_copy(
        update={"content_id": "priv", "source": "extension"}
    )
    read_router.reset_catalog()
    coverage = client.get("/v1/explain/coverage?content_id=priv&persona=newcomer")
    explain = client.post(
        "/v1/explain?persona=newcomer", json={"content_id": "priv", "demand_id": "d1"}
    )
    assert coverage.status_code == explain.status_code == 404
    assert coverage.json() == explain.json()
    assert "recognised" not in coverage.text
