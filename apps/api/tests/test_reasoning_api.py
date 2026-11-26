"""Pre-read questions and "Why would this be true?" through the real API (finals w3-reasoning).

In-memory stores, a scripted LLM for the three new tasks, a fake Check Grounding that cites the
facts sharing words with the answer, and embeddings that fail (so ranking is word overlap) unless
a test sets them. Demo personas carry the intent personas: trader = professional,
policy_student = student, newcomer = self_directed.
"""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import llm
from app.content import router as read_router
from app.explain import grounding, preread_questions, reasoning_router, why_true
from app.explain.grounding import GroundedClaim, GroundingResult, GroundingUnavailable
from app.graph.loader import get_graph, set_graph
from app.main import app
from app.store.content_repo import InMemoryContentStore, set_content_store
from app.store.reader_repo import sub_path
from app.store.spend_repo import today_utc
from tests.fake_auth import auth
from tests.fakes import meta
from tests.test_reasoning_pure import P0, P1, P2, article
from tests.test_scorer import GRAPH

RKEY = "a" * 40
BKEY = "b" * 40
NOTE = f"{RKEY}-{BKEY}"
CLAIM = "The bank held rates; analysts expect the decision to weigh on shares."
GOOD_DRAFT = {
    "questions": [
        {
            "question": "What reason does the central bank give for its decision?",
            "answer_sentence": "It said inflation was still above target.",
            "answer": "The bank said inflation was still above target.",
        },
        {
            "question": "What do economists expect to happen to prices next year?",
            "answer_sentence": "Economists expect prices to ease next year.",
            "answer": "Economists expect prices to ease next year.",
        },
        {
            "question": "How did bank shares move after the news?",
            "answer_sentence": "Bank shares fell 2% after the news.",
            "answer": "Bank shares fell 2% after the news.",
        },
    ]
}
FOLLOW_UP = {"question": "What would need to hold for inflation to keep rates where they are?"}


class ReasonLLM:
    def __init__(self) -> None:
        self.queues: dict[str, list] = {
            "preread_questions": [GOOD_DRAFT],
            "question_check": [{"issue": "none", "reason": ""}],
            "why_followup": [FOLLOW_UP],
            "why_select": [{"picks": [{"index": 1, "relation": "reason"}]}],
        }
        self.calls: list[dict] = []

    def script(self, task: str, items: list) -> None:
        self.queues[task] = list(items)

    def count(self, task: str) -> int:
        return sum(c["task"] == task for c in self.calls)

    async def __call__(self, task, schema, prompt_vars, **_):
        self.calls.append({"task": task, "vars": prompt_vars})
        queue = self.queues[task]
        item = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(item, Exception):
            raise item
        return llm.LLMResult(schema.model_validate(item), meta("vertex_ai/x", 0.001, task))


class FakeGround:
    """Cites every fact that shares two or more 4-letter words with the answer."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, list[str]]] = []
        self.fail = False

    async def __call__(self, answer, facts, *, require_fact=None, **_):
        self.calls.append((answer, list(facts)))
        if self.fail:
            raise GroundingUnavailable("timeout")
        a = {w for w in answer.lower().replace(".", "").split() if len(w) >= 4}
        cited = tuple(
            i for i, f in enumerate(facts)
            if len(a & {w for w in f.lower().replace(".", "").split() if len(w) >= 4}) >= 2
        )  # fmt: skip
        return GroundingResult(0.9, (GroundedClaim(answer, 0.9, bool(cited), cited),), 0.0001)


@pytest.fixture
def fake(monkeypatch):
    f = ReasonLLM()
    monkeypatch.setattr(llm, "run_with_meta", f)
    return f


@pytest.fixture
def ground(monkeypatch):
    g = FakeGround()
    monkeypatch.setattr(grounding, "check", g)
    return g


@pytest.fixture(autouse=True)
def setup(monkeypatch, fake, ground, docs):
    async def no_embed(*_, **__):
        raise llm.LLMUnavailable("MODEL_EMBED is not configured")

    monkeypatch.setattr(llm, "embed", no_embed)
    monkeypatch.setenv("GROUNDING_CHECK_ENABLED", "true")
    monkeypatch.setattr(reasoning_router, "is_first_article", lambda *_: False)
    from app.config import get_settings

    get_settings.cache_clear()
    why_true.reset_vectors()
    store = InMemoryContentStore()
    store.docs["art"] = article("art")
    store.docs["other"] = article("other")
    set_content_store(store)
    read_router.reset_catalog()
    previous = get_graph()
    set_graph(GRAPH)
    docs.docs[f"explanations/{RKEY}"] = {
        "part": "restatement", "verified": True, "content_id": "art", "paragraph_id": "p0",
        "mode": "paragraph", "author_says": CLAIM,
    }  # fmt: skip
    yield
    set_graph(previous)
    set_content_store(None)
    read_router.reset_catalog()
    get_settings.cache_clear()


@pytest.fixture
def client():
    return TestClient(app, headers=auth("demo1", anonymous=True))


def get(client, path, persona="policy_student", content_id="art"):
    return client.get(f"/v1/reasoning/{path}?content_id={content_id}&persona={persona}")


def post(client, path, body, persona="policy_student"):
    return client.post(f"/v1/reasoning/{path}?persona={persona}", json=body)


def counted(docs) -> int:
    doc = docs.docs.get(sub_path("demo1", "explain_counts", today_utc())) or {}
    return int(doc.get("count", 0))


# ---------------------------------------------------------------- modes


def test_modes_follow_the_persona_matrix(client):
    student = get(client, "modes").json()
    assert student == {
        "preread": True, "why": True, "suggest": ["d1", "d2", "para:p0", "para:p2"]
    }  # fmt: skip
    pro = get(client, "modes", persona="trader").json()
    assert pro == {"preread": False, "why": True, "suggest": []}  # on demand only
    selfd = get(client, "modes", persona="newcomer").json()
    assert selfd["preread"] is False  # optional: only in deeper exploration
    assert selfd["why"] is True and selfd["suggest"] == ["d1", "d2", "para:p0", "para:p2"]


def test_nothing_is_offered_unasked_on_the_readers_first_article(client, monkeypatch):
    monkeypatch.setattr(reasoning_router, "is_first_article", lambda *_: True)
    assert get(client, "modes").json() == {"preread": False, "why": True, "suggest": []}
    assert get(client, "preread").json() == {"enabled": False, "questions": []}


def test_why_switched_off_hides_the_link_and_refuses(client, monkeypatch, fake):
    monkeypatch.setattr(reasoning_router.policy, "enabled", lambda *_a, **_k: False)
    assert get(client, "modes").json()["why"] is False
    assert post(client, "why", {"content_id": "art", "note_id": NOTE}).status_code == 403
    body = {"content_id": "art", "follow_up_id": RKEY}
    assert post(client, "why/follow-up", body).status_code == 403
    assert fake.calls == []


def test_an_unreadable_article_is_404(client):
    assert get(client, "modes", content_id="nope").status_code == 404
    assert get(client, "preread", content_id="nope").status_code == 404


# ---------------------------------------------------------------- pre-read


def test_preread_generates_checks_caches_and_serves_questions_only(client, fake, ground, docs):
    first = get(client, "preread").json()
    assert first["enabled"] is True
    assert first["questions"] == [q["question"] for q in GOOD_DRAFT["questions"]]
    assert fake.count("preread_questions") == 1 and fake.count("question_check") == 3
    assert len(ground.calls) == 3
    # Article text only in the prompt; no answer sentence or answer goes to the client.
    gen = next(c for c in fake.calls if c["task"] == "preread_questions")
    assert set(gen["vars"]) == preread_questions.PROMPT_VAR_KEYS
    assert "demo1" not in str(fake.calls)
    entry = docs.docs["reasoning_preread/art"]
    assert [q["paragraph_id"] for q in entry["questions"]] == ["p0", "p1", "p2"]
    assert counted(docs) == 1
    again = get(client, "preread").json()
    assert again == first and fake.count("preread_questions") == 1
    assert counted(docs) == 1


def test_preread_is_never_generated_for_a_professional_or_with_grounding_off(
    client, fake, monkeypatch
):
    assert get(client, "preread", persona="trader").json() == {"enabled": False, "questions": []}
    monkeypatch.setenv("GROUNDING_CHECK_ENABLED", "false")
    from app.config import get_settings

    get_settings.cache_clear()
    assert get(client, "preread").json() == {"enabled": False, "questions": []}
    assert fake.calls == []


def test_each_failed_check_drops_its_question_and_fewer_than_two_shows_none(client, fake, docs):
    draft = {
        "questions": [
            {**GOOD_DRAFT["questions"][0], "answer_sentence": "It said inflation is high."},
            {**GOOD_DRAFT["questions"][1], "answer": "Gold prices will surge wildly tomorrow."},
            GOOD_DRAFT["questions"][2],
        ]
    }
    fake.script("preread_questions", [draft])
    assert get(client, "preread").json() == {"enabled": True, "questions": []}
    assert docs.docs["reasoning_preread/art"]["dropped"] == {"not_verbatim": 1, "not_grounded": 1}
    assert docs.docs["reasoning_preread/art"]["questions"] == []
    assert get(client, "preread").json()["questions"] == []  # cached: no second generation
    assert fake.count("preread_questions") == 1


def test_a_question_the_judge_rejects_is_dropped(client, fake):
    fake.script("question_check", [{"issue": "states_claim", "reason": "x"}, {"issue": "none"}])
    questions = get(client, "preread").json()["questions"]
    assert questions == [q["question"] for q in GOOD_DRAFT["questions"][1:]]


def test_a_verdict_word_question_never_reaches_the_judge(client, fake):
    bad = {**GOOD_DRAFT["questions"][0], "question": "Is it true that the bank held rates?"}
    fake.script("preread_questions", [{"questions": [bad, *GOOD_DRAFT["questions"][1:]]}])
    assert len(get(client, "preread").json()["questions"]) == 2
    assert fake.count("question_check") == 2


def test_an_unreachable_check_is_not_cached_and_still_counts_what_was_spent(
    client, fake, ground, docs
):
    # The generator was billed, so the unit stays used (service.serve's rule): only a run that
    # billed nothing is refunded.
    ground.fail = True
    assert get(client, "preread").json() == {"enabled": True, "questions": []}
    assert "reasoning_preread/art" not in docs.docs and counted(docs) == 1
    ground.fail = False
    fake.script("question_check", [llm.LLMUnavailable("down")])
    assert get(client, "preread").json()["questions"] == []
    assert "reasoning_preread/art" not in docs.docs and counted(docs) == 2
    assert fake.count("preread_questions") == 2


def test_a_failed_cache_write_still_answers_and_frees_the_flight(client, docs, monkeypatch):
    async def broken(*_a, **_k):
        raise RuntimeError("firestore down")

    monkeypatch.setattr(reasoning_router.ReasoningRepo, "put_preread", broken)
    monkeypatch.setattr(reasoning_router.ReasoningRepo, "put_why", broken)
    out = get(client, "preread")
    assert out.status_code == 200 and len(out.json()["questions"]) == 3
    why = post(client, "why", {"content_id": "art", "note_id": NOTE})
    assert why.status_code == 200 and why.json()["status"] == "ok"
    assert why.json()["follow_up_id"] is None  # nothing stored to make a follow-up from
    assert reasoning_router._inflight == {}
    assert counted(docs) == 2  # both were billed


def test_a_generator_failure_shows_nothing_and_refunds(client, fake, docs):
    fake.script("preread_questions", [llm.LLMUnavailable("down")])
    assert get(client, "preread").json() == {"enabled": True, "questions": []}
    assert counted(docs) == 0 and "reasoning_preread/art" not in docs.docs


def test_capped_readers_get_no_generation(client, fake, monkeypatch):
    monkeypatch.setenv("ANON_EXPLAIN_DAILY_CAP", "0")
    from app.config import get_settings

    get_settings.cache_clear()
    assert get(client, "preread").json() == {"enabled": True, "questions": []}
    assert fake.calls == []
    assert post(client, "why", {"content_id": "art", "note_id": NOTE}).json()["status"] == "capped"


class Quota:
    def __init__(self, room: bool) -> None:
        self.room, self.reserved, self.refunded = room, 0, 0

    async def reserve(self) -> bool:
        self.reserved += self.room
        return self.room

    async def refund(self) -> None:
        self.refunded += 1

    @property
    def pair(self):
        return self.reserve, self.refund


def test_concurrent_callers_share_one_generation_and_only_the_creator_reserves():
    made = []

    async def make():
        made.append(1)
        await asyncio.sleep(0.01)
        return ["q"], 0.01

    creator, joiner = Quota(True), Quota(False)  # the joiner is over its own cap

    async def both():
        first = asyncio.ensure_future(reasoning_router._single("k", creator.pair, make, []))
        await asyncio.sleep(0)
        second = reasoning_router._single("k", joiner.pair, make, [])
        return await asyncio.gather(first, second)

    assert asyncio.run(both()) == [["q"], ["q"]] and len(made) == 1
    assert (creator.reserved, creator.refunded, joiner.reserved) == (1, 0, 0)
    assert reasoning_router._inflight == {}


def test_a_capped_creator_starts_nothing_and_a_failed_run_is_refunded():
    async def boom():
        raise RuntimeError("x")

    capped = Quota(False)
    assert asyncio.run(reasoning_router._single("k", capped.pair, boom, ["capped"])) == ["capped"]
    assert reasoning_router._inflight == {}
    ok = Quota(True)
    with pytest.raises(RuntimeError):
        asyncio.run(reasoning_router._single("k", ok.pair, boom, []))
    assert ok.refunded == 1 and reasoning_router._inflight == {}

    async def free():
        return ["q"], 0.0

    nothing_billed = Quota(True)
    assert asyncio.run(reasoning_router._single("k", nothing_billed.pair, free, [])) == ["q"]
    assert nothing_billed.refunded == 1


# ---------------------------------------------------------------- why would this be true?


def test_why_on_a_note_shows_the_selected_sentences_verbatim_and_caches_them(
    client, fake, ground, docs
):
    out = post(client, "why", {"content_id": "art", "note_id": NOTE}).json()
    assert out["status"] == "ok" and out["follow_up_id"]
    assert out["sentences"]
    texts = [P0, P1, P2]
    assert all(any(s in t for t in texts) for s in out["sentences"])
    assert all(s not in P0 for s in out["sentences"])  # the note's own paragraph is excluded
    select = next(c for c in fake.calls if c["task"] == "why_select")
    assert set(select["vars"]) == why_true.SELECT_VAR_KEYS
    assert select["vars"]["claim"] == CLAIM and "[1] " in select["vars"]["sentences"]
    assert "demo1" not in str(fake.calls)
    assert ground.calls == []  # Check Grounding is not part of why-true (gate run 1)
    assert counted(docs) == 1
    entry = docs.docs[f"reasoning_why/{out['follow_up_id']}"]
    assert entry["claim_source"] == "note" and entry["sentences"] == out["sentences"]
    again = post(client, "why", {"content_id": "art", "note_id": NOTE}).json()
    assert again == out and fake.count("why_select") == 1 and counted(docs) == 1


@pytest.mark.parametrize(
    "picks",
    [[], [{"index": 99, "relation": "reason"}]],
    ids=["nothing picked", "a number outside the list"],
)
def test_why_with_nothing_selected_is_none_and_cached(client, fake, docs, picks):
    fake.script("why_select", [{"picks": picks}])
    out = post(client, "why", {"content_id": "art", "note_id": NOTE}).json()
    assert out == {"status": "none", "sentences": [], "follow_up_id": None}
    assert any(k.startswith("reasoning_why/") for k in docs.docs)


def test_why_with_the_selector_unreachable_is_never_cached_and_refunds(client, fake, docs):
    fake.script("why_select", [llm.LLMUnavailable("down")])
    out = post(client, "why", {"content_id": "art", "note_id": NOTE}).json()
    assert out == {"status": "unavailable", "sentences": [], "follow_up_id": None}
    assert not any(k.startswith("reasoning_why/") for k in docs.docs) and counted(docs) == 0


def test_why_works_with_check_grounding_off(client, monkeypatch):
    monkeypatch.setenv("GROUNDING_CHECK_ENABLED", "false")
    from app.config import get_settings

    get_settings.cache_clear()
    assert post(client, "why", {"content_id": "art", "note_id": NOTE}).json()["status"] == "ok"


@pytest.mark.parametrize(
    "entry_change",
    [{"verified": False}, {"content_id": "other"}, {"part": "background"}, None],
)
def test_why_needs_a_verified_note_of_this_article(client, docs, entry_change):
    if entry_change is None:
        del docs.docs[f"explanations/{RKEY}"]
    else:
        docs.docs[f"explanations/{RKEY}"] |= entry_change
    assert post(client, "why", {"content_id": "art", "note_id": NOTE}).status_code == 404


def test_why_on_a_selection_uses_the_whole_sentence_and_excludes_it(client, fake):
    start = P2.index("Bank shares")
    body = {"content_id": "art", "paragraph_id": "p2", "start": start, "end": start + 5}
    out = post(client, "why", body).json()
    select = next(c for c in fake.calls if c["task"] == "why_select")
    assert select["vars"]["claim"] == "Bank shares fell 2% after the news."
    assert "Bank shares fell 2% after the news." not in select["vars"]["sentences"]
    assert out["status"] == "ok"


@pytest.mark.parametrize(
    "body",
    [
        {"content_id": "art"},
        {"content_id": "art", "note_id": NOTE, "paragraph_id": "p0", "start": 0, "end": 4},
        {"content_id": "art", "paragraph_id": "p0", "start": 0},
        {"content_id": "art", "note_id": "not-a-key"},
        {"content_id": "art", "note_id": NOTE, "claim": "free text"},
    ],
)
def test_a_why_request_names_exactly_one_claim_and_never_free_text(client, body):
    assert post(client, "why", body).status_code == 422


def test_embeddings_rank_the_shortlist_when_available(client, fake, monkeypatch):
    seen = []

    async def embed(texts, *, task_type, settings=None):
        seen.append((task_type, len(texts)))
        doc_vectors = [[1.0, 0.0] if "inflation" in t else [0.0, 1.0] for t in texts]
        vectors = [[0.8, 0.6]] if task_type == "RETRIEVAL_QUERY" else doc_vectors
        return llm.EmbedResult(vectors, "m", 1, 0.0)

    monkeypatch.setattr(llm, "embed", embed)
    post(client, "why", {"content_id": "art", "note_id": NOTE})
    post(client, "why", {"content_id": "art", "paragraph_id": "p2", "start": 0, "end": 4})
    assert seen[0] == ("RETRIEVAL_DOCUMENT", 4) and seen[1] == ("RETRIEVAL_QUERY", 1)
    assert fake.count("why_select") == 2  # each shortlist went to the selector


# ---------------------------------------------------------------- follow-up


def _why_id(client) -> str:
    return post(client, "why", {"content_id": "art", "note_id": NOTE}).json()["follow_up_id"]


def test_follow_up_is_made_once_checked_and_stored(client, fake, docs):
    key = _why_id(client)
    body = {"content_id": "art", "follow_up_id": key}
    out = post(client, "why/follow-up", body).json()
    assert out == {"follow_up": FOLLOW_UP["question"], "capped": False}
    call = next(c for c in fake.calls if c["task"] == "why_followup")
    assert set(call["vars"]) == why_true.FOLLOW_UP_VAR_KEYS
    assert docs.docs[f"reasoning_why/{key}"]["follow_up_done"] is True
    assert counted(docs) == 2
    assert post(client, "why/follow-up", body).json() == out
    assert fake.count("why_followup") == 1 and counted(docs) == 2


def test_a_follow_up_the_judge_rejects_is_never_shown(client, fake, docs):
    fake.script("question_check", [{"issue": "asserts_true_or_false", "reason": "x"}])
    key = _why_id(client)
    out = post(client, "why/follow-up", {"content_id": "art", "follow_up_id": key}).json()
    assert out["follow_up"] is None
    assert docs.docs[f"reasoning_why/{key}"]["follow_up_done"] is True  # a settled "no"


def test_a_follow_up_that_could_not_be_checked_is_not_stored(client, fake, docs):
    fake.script("question_check", [llm.LLMUnavailable("down")])
    key = _why_id(client)
    out = post(client, "why/follow-up", {"content_id": "art", "follow_up_id": key}).json()
    assert out["follow_up"] is None
    assert docs.docs[f"reasoning_why/{key}"]["follow_up_done"] is False
    assert counted(docs) == 2  # the writer was billed


def test_a_follow_up_whose_writer_failed_is_refunded(client, fake, docs):
    fake.script("why_followup", [llm.LLMUnavailable("down")])
    key = _why_id(client)
    out = post(client, "why/follow-up", {"content_id": "art", "follow_up_id": key}).json()
    assert out["follow_up"] is None and counted(docs) == 1


def test_follow_up_needs_an_ok_why_entry_of_this_article(client, docs, monkeypatch):
    assert (
        post(client, "why/follow-up", {"content_id": "art", "follow_up_id": "c" * 40}).status_code
        == 404
    )
    key = _why_id(client)
    assert (
        post(client, "why/follow-up", {"content_id": "other", "follow_up_id": key}).status_code
        == 404
    )
    docs.docs[f"reasoning_why/{key}"] |= {"status": "none", "sentences": []}
    assert (
        post(client, "why/follow-up", {"content_id": "art", "follow_up_id": key}).status_code == 404
    )


def test_follow_up_respects_the_cap(client, docs, monkeypatch, fake):
    key = _why_id(client)
    monkeypatch.setenv("ANON_EXPLAIN_DAILY_CAP", "1")
    from app.config import get_settings

    get_settings.cache_clear()
    out = post(client, "why/follow-up", {"content_id": "art", "follow_up_id": key}).json()
    assert out == {"follow_up": None, "capped": True}
    assert fake.count("why_followup") == 0


def test_stale_why_entries_are_rebuilt_after_a_reingest(client, fake, docs):
    key = _why_id(client)
    docs.docs[f"reasoning_why/{key}"]["fingerprint"] = "old"
    post(client, "why", {"content_id": "art", "note_id": NOTE})
    assert fake.count("why_select") == 2


def test_the_reasoning_caches_hold_no_reader_identifier(client, docs):
    get(client, "preread")
    key = _why_id(client)
    post(client, "why/follow-up", {"content_id": "art", "follow_up_id": key})
    cached = {p: d for p, d in docs.docs.items() if p.startswith("reasoning_")}
    assert cached and "demo1" not in str(cached)


def test_created_at_is_now():
    d = article()
    entry = preread_questions.entry(preread_questions.Outcome(()), d, datetime.now(UTC))
    assert datetime.now(UTC) - entry["created_at"] < timedelta(seconds=5)
