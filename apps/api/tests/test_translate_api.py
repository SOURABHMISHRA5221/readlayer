"""Notes in the reader's language through the real API (finals w2-languages): the setting, the
flag, part-by-part fallback, the cache, single-flight, the daily cap and "This is wrong".
In-memory stores, scripted LLM, scripted Cloud Translation. No network."""

import asyncio

import pytest
from fastapi.testclient import TestClient

from app import config, llm
from app.content import router as read_router
from app.explain import service, translate
from app.graph.loader import get_graph, set_graph
from app.ingest.models import StoredParagraph
from app.main import app
from app.store.content_repo import InMemoryContentStore, set_content_store
from app.store.reader_repo import UserProfile
from tests.fakes import BG_FAIL, FAIL, GOOD_DRAFT, PASS, auth
from tests.test_scorer import GRAPH, demand, doc
from tests.test_translate import Back, TranslateLLM

TEXT = "Analysts said the yield_curve may invert soon. Rates were 4 per cent."
SAYS = GOOD_DRAFT["author_says"]  # "Analysts said the curve may invert."
BG = GOOD_DRAFT["background"]
SAYS_HI = "विश्लेषकों ने कहा कि curve उलट सकता है।"
BG_HI = "Yield curve (यील्ड कर्व) अलग-अलग अवधि के कर्ज़ की ब्याज दरें दिखाता है।"
SAYS_BACK = "Analysts said the curve may invert."
BG_BACK = "A yield curve shows interest rates for loans of different lengths."


def by_text(texts: dict[str, str]):
    """translate replies keyed by the English text it is given (parts run concurrently)."""

    class Keyed(TranslateLLM):
        async def __call__(self, task, schema, prompt_vars, **kw):
            if task == "translate":
                self.calls.append({"task": task, "vars": prompt_vars})
                item = texts[prompt_vars["english"]]
                if isinstance(item, Exception):
                    raise item
                return llm.LLMResult(schema.model_validate({"text": item}), _meta(task))
            return await super().__call__(task, schema, prompt_vars, **kw)

    return Keyed()


def _meta(task):
    from tests.fakes import meta

    return meta("vertex_ai/quality", 0.001, task)


class KeyedBack(Back):
    async def __call__(self, body: dict) -> dict:
        self.bodies.append(body)
        text = body["contents"][0]
        out = {SAYS_HI: SAYS_BACK, BG_HI: BG_BACK}.get(text, "something else entirely")
        return {"translations": [{"translatedText": out}]}


@pytest.fixture
def fake(monkeypatch):
    f = by_text({SAYS: SAYS_HI, BG: BG_HI})
    monkeypatch.setattr(llm, "run_with_meta", f)
    return f


@pytest.fixture
def back(spend):
    t = KeyedBack()
    translate.set_transport(t)
    translate.reset_refusal()
    yield t
    translate.set_transport(None)
    translate.reset_refusal()


@pytest.fixture
def client(fake, back):
    store = InMemoryContentStore()
    paras = [StoredParagraph(id="p0", text=TEXT, structure=0.0)]
    store.docs["art"] = doc([demand("d1", "c_yield_curve")], paras, content_id="art")
    set_content_store(store)
    read_router.reset_catalog()
    previous = get_graph()
    set_graph(GRAPH)
    service._inflight.clear()
    service._tr_inflight.clear()
    yield TestClient(app, headers=auth("demo1", anonymous=True))
    set_graph(previous)
    set_content_store(None)
    read_router.reset_catalog()


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv("TRANSLATE_ENABLED", "true")
    config.get_settings.cache_clear()
    yield
    config.get_settings.cache_clear()


def ask(client):
    return client.post(
        "/v1/explain?persona=newcomer", json={"content_id": "art", "demand_id": "d1"}
    )


def hindi(client):
    r = client.patch("/v1/me/settings", json={"language": "hi"})
    assert r.status_code == 200 and r.json()["language"] == "hi"


def translations(docs) -> list[dict]:
    return [
        d
        for p, d in docs.docs.items()
        if p.startswith("explanations/") and d["part"] == "translation"
    ]


# ---------------------------------------------------------------- the setting


def test_the_language_setting_round_trips_and_rejects_unknown_codes(client):
    hindi(client)
    assert client.get("/v1/me/profile?persona=newcomer").json()["settings"]["language"] == "hi"
    assert client.patch("/v1/me/settings", json={"language": "fr"}).status_code == 422


def test_languages_are_offered_only_when_the_flag_is_on(client, monkeypatch):
    assert client.get("/v1/me/profile?persona=newcomer").json()["languages"] == []
    monkeypatch.setenv("TRANSLATE_ENABLED", "true")
    config.get_settings.cache_clear()
    try:
        offered = client.get("/v1/me/profile?persona=newcomer").json()["languages"]
    finally:
        config.get_settings.cache_clear()
    assert [o["code"] for o in offered] == ["hi", "ta", "zh-CN", "ms", "hi-Latn"]
    assert [o["code"] for o in offered if o["beta"]] == ["hi-Latn"]


def test_an_unknown_stored_language_reads_as_english():
    assert UserProfile.model_validate({"language": "xx"}).language == "en"
    assert UserProfile.model_validate({}).language == "en"


# ---------------------------------------------------------------- flag off and English


def test_flag_off_changes_nothing_but_the_new_defaults(client, fake, back, docs):
    hindi(client)
    body = ask(client).json()
    assert body["author_says"] == SAYS and body["background"] == BG
    assert (body["author_says_language"], body["background_language"]) == ("en", "en")
    assert body["translation"] == "none" and body["original"] is None
    assert len(body["id"].split("-")) == 2
    assert fake.count("translate") == 0 and back.bodies == [] and translations(docs) == []


def test_an_english_reader_gets_no_translation(on, client, fake):
    body = ask(client).json()
    assert body["translation"] == "none" and fake.count("translate") == 0


# ---------------------------------------------------------------- translated


def test_both_parts_translated_cached_and_shared(on, client, fake, back, docs):
    hindi(client)
    body = ask(client).json()
    assert body["author_says"] == SAYS_HI and body["background"] == BG_HI
    assert (body["author_says_language"], body["background_language"]) == ("hi", "hi")
    assert body["translation"] == "translated"
    assert body["original"] == {"author_says": SAYS, "background": BG}
    assert len(body["id"].split("-")) == 4
    stored = translations(docs)
    assert sorted(d["of"] for d in stored) == ["background", "restatement"]
    assert all(d["language"] == "hi" and d["verified"] for d in stored)

    second = ask(client).json()  # all four entries cached now
    assert second["author_says"] == SAYS_HI and second["id"] == body["id"]
    assert fake.count("translate") == 2


def test_only_the_translation_reaches_cloud_translation_and_no_reader_data_any_prompt(
    on, client, fake, back
):
    hindi(client)
    ask(client)
    assert sorted(b["contents"][0] for b in back.bodies) == sorted([SAYS_HI, BG_HI])
    sent = [c for c in fake.calls if c["task"] in ("translate", "verify_translation")]
    for c in sent:
        blob = repr(c["vars"])
        assert "demo1" not in blob and "newcomer" not in blob
        assert "unaware" not in blob and "heard of" not in blob  # no band


def test_a_failed_background_translation_keeps_the_english_background(on, client, monkeypatch):
    monkeypatch.setattr(llm, "run_with_meta", by_text({SAYS: SAYS_HI, BG: "बैंक 7 प्रतिशत"}))
    hindi(client)
    body = ask(client).json()
    assert body["author_says"] == SAYS_HI and body["background"] == BG
    assert (body["author_says_language"], body["background_language"]) == ("hi", "en")
    assert body["translation"] == "partial"
    assert body["original"] == {"author_says": SAYS, "background": None}


def test_judge_rejections_show_the_english_card(on, client, fake, docs):
    fake.script("verify_translation", [FAIL])
    hindi(client)
    body = ask(client).json()
    assert body["author_says"] == SAYS and body["translation"] == "english_fallback"
    assert body["original"] is None
    assert all(not d["verified"] and d["text"] is None for d in translations(docs))


def test_a_transient_failure_shows_english_and_is_retried_next_time(on, client, fake, docs):
    fake.script("verify_translation", [llm.LLMUnavailable("down"), PASS])
    hindi(client)
    first = ask(client).json()
    assert first["translation"] in ("english_fallback", "partial")
    second = ask(client).json()
    assert second["translation"] == "translated"


def test_a_definition_card_is_never_translated(on, client, fake):
    fake.script("verify", [FAIL])
    hindi(client)
    body = ask(client).json()
    assert body["kind"] == "definition" and body["translation"] == "none"
    assert fake.count("translate") == 0


def test_a_rejected_english_background_translates_the_restatement_only(on, client, fake):
    fake.script("verify_background", [BG_FAIL])
    hindi(client)
    body = ask(client).json()
    assert body["author_says"] == SAYS_HI and body["background"] is None
    assert body["translation"] == "translated" and len(body["id"].split("-")) == 3


def test_a_regenerated_english_note_never_gets_the_old_translation(on, client, docs):
    hindi(client)
    ask(client)
    old = {d["english_sha1"] for d in translations(docs)}
    key = translate.translation_key("a" * 40, SAYS + " Changed.", "hi", translate.version())
    assert key not in {p.split("/")[1] for p in docs.docs}
    assert translate.sha1(SAYS) in old


# ---------------------------------------------------------------- "This is wrong"


def test_this_is_wrong_on_a_translated_card_evicts_every_entry(on, client, docs):
    hindi(client)
    card = ask(client).json()
    r = client.post(
        f"/v1/explain/{card['id']}/report?persona=newcomer",
        json={"event_id": "e1", "content_id": "art", "concept_id": "c_yield_curve"},
    )
    assert r.status_code == 200 and r.json()["evicted"] is True
    left = [p for p in docs.docs if p.startswith("explanations/")]
    assert left == []


# ---------------------------------------------------------------- the daily cap


def test_a_translation_of_a_cached_english_card_counts_once_against_the_cap(
    on, client, monkeypatch
):
    ask(client)  # English, cached, 1 unit
    monkeypatch.setenv("ANON_EXPLAIN_DAILY_CAP", "1")
    config.get_settings.cache_clear()
    hindi(client)
    body = ask(client).json()
    assert body["translation"] == "capped" and body["author_says"] == SAYS


def test_a_request_that_generated_the_english_pays_nothing_more(on, client, monkeypatch):
    monkeypatch.setenv("ANON_EXPLAIN_DAILY_CAP", "1")
    config.get_settings.cache_clear()
    hindi(client)
    body = ask(client).json()  # one unit for English and translation together
    assert body["translation"] == "translated"


# ---------------------------------------------------------------- single flight


def test_single_flight_shares_one_translation(on, fake, back):
    from app.explain.inputs import ConceptBrief, ExplainInputs
    from app.explain.models import Card
    from app.store.docstore import InMemoryDocStore
    from app.store.explain_repo import ExplainRepo

    repo = ExplainRepo(InMemoryDocStore())
    served = service.Served(
        "a" * 40 + "-" + "b" * 40, "verified", "hit", Card(background=None, author_says=SAYS), True
    )
    concept = ConceptBrief("c_yield_curve", "Yield curve", "Rates by maturity.", ())
    inputs = ExplainInputs(
        "span", "art", "p0", "yield_curve", TEXT, TEXT, (concept,), "heard of", None, "normal"
    )

    async def ok() -> bool:
        return True

    async def nothing() -> None:
        return None

    async def both():
        calls = (
            service.localise(served, inputs, "hi", repo, reserve=ok, refund=nothing)
            for _ in range(2)
        )
        return await asyncio.gather(*calls)

    a, b = asyncio.run(both())
    assert a.explanation.author_says == SAYS_HI == b.explanation.author_says
    assert fake.count("translate") == 1


def _explain_count(docs) -> int:
    rows = [d for p, d in docs.docs.items() if "/explain_counts/" in p]
    return sum(int(d.get("count", 0)) for d in rows)


def test_a_translation_that_ran_no_model_is_refunded(on, client, docs, monkeypatch):
    ask(client)  # English cached: 1 unit
    assert _explain_count(docs) == 1
    budget = llm.BudgetExceeded("cap")
    monkeypatch.setattr(llm, "run_with_meta", by_text({SAYS: budget, BG: budget}))
    hindi(client)
    body = ask(client).json()
    assert body["translation"] == "english_fallback"
    assert _explain_count(docs) == 1  # reserved, then refunded


def test_a_paused_cloud_translation_costs_the_reader_nothing(on, client, docs):
    ask(client)
    translate._refuse_for(60)
    hindi(client)
    body = ask(client).json()
    assert body["translation"] == "english_fallback"
    assert _explain_count(docs) == 1


def test_a_part_served_but_not_cached_does_not_cache_its_translation(on, fake, back):
    from app.explain.inputs import ConceptBrief, ExplainInputs
    from app.explain.models import Card
    from app.store.docstore import InMemoryDocStore
    from app.store.explain_repo import ExplainRepo

    store = InMemoryDocStore()
    repo = ExplainRepo(store)
    served = service.Served(
        "a" * 40 + "-" + "b" * 40, "verified", "verified_first",
        Card(background=BG, author_says=SAYS), False,
        counts={"generated": 1}, uncached=frozenset({"restatement"}),
    )  # fmt: skip
    concept = ConceptBrief("c_yield_curve", "Yield curve", "Rates by maturity.", ())
    inputs = ExplainInputs(
        "span", "art", "p0", "yield_curve", TEXT, TEXT, (concept,), "heard of", None, "normal"
    )

    async def ok() -> bool:
        return True

    async def nothing() -> None:
        return None

    out = asyncio.run(service.localise(served, inputs, "hi", repo, reserve=ok, refund=nothing))
    assert out.explanation.author_says == SAYS_HI  # served
    stored = [d for p, d in store.docs.items() if d.get("part") == "translation"]
    assert [d["of"] for d in stored] == ["background"]  # only the cached part's translation
