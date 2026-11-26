"""Translating a verified note part (finals w2-languages): the word checks, the Cloud Translation
client, the judge and the one retry. Scripted LLM and a scripted Cloud Translation transport;
no network."""

import asyncio

import httpx
import pytest

from app import config, llm
from app.explain import grounding, translate
from app.explain.translate import TranslateUnavailable
from tests.fakes import FAIL, PASS, ExplainLLM
from tests.test_grounding import Transport as GroundTransport
from tests.test_grounding import response as ground_response

ENGLISH = "Analysts said the RBI may raise the repo rate by 25 basis points."
HINDI = "विश्लेषकों ने कहा कि RBI repo rate (रेपो दर) में 25 आधार अंक की बढ़ोतरी कर सकता है।"
BACK = "Analysts said the RBI may increase the repo rate by 25 basis points."
TERMS = ["Repo rate"]


class TranslateLLM(ExplainLLM):
    """ExplainLLM plus the two translation tasks."""

    def __init__(self, translations=None, verdicts=None, **kw):
        super().__init__(**kw)
        self.queues["translate"] = list(translations or [{"text": HINDI}])
        self.queues["verify_translation"] = list(verdicts or [PASS])


class Back:
    """A scripted Cloud Translation transport: answers in order, the last one repeats."""

    def __init__(self, *answers) -> None:
        self.answers = list(answers) or [BACK]
        self.bodies: list[dict] = []

    async def __call__(self, body: dict) -> dict:
        self.bodies.append(body)
        a = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(a, Exception):
            raise a
        return a if isinstance(a, dict) else {"translations": [{"translatedText": a}]}


@pytest.fixture
def back(spend):
    t = Back()
    translate.set_transport(t)
    translate.reset_refusal()
    yield t
    translate.set_transport(None)
    translate.reset_refusal()


@pytest.fixture
def grounding_on(monkeypatch):
    monkeypatch.setenv("GROUNDING_CHECK_ENABLED", "true")
    config.get_settings.cache_clear()
    yield
    config.get_settings.cache_clear()
    grounding.set_transport(None)


def run_part(fake, english=ENGLISH, language="hi"):
    return asyncio.run(translate.translate_part("restatement", english, language, TERMS, run=fake))


# ---------------------------------------------------------------- word checks


def test_meaning_keeps_hedges_and_attribution():
    assert translate.meaning_reasons(ENGLISH, BACK) == []
    dropped = translate.meaning_reasons(ENGLISH, "The RBI will raise the repo rate.")
    assert [r.split(":")[0] for r in dropped] == ["hedge_dropped", "attribution_dropped"]


def test_negation_must_match_in_both_directions():
    assert translate.meaning_reasons("It did not rise.", "It rose.")[0].startswith(
        "negation_dropped"
    )
    assert translate.meaning_reasons("It rose.", "It did not rise.")[0].startswith("negation_added")
    assert translate.meaning_reasons("It didn't rise.", "It did not rise.") == []


def test_the_english_term_stays_when_the_note_names_it():
    assert translate.term_reasons(ENGLISH, HINDI, TERMS) == []
    assert translate.term_reasons(ENGLISH, "रेपो दर में बढ़ोतरी", TERMS) == [
        "term_missing: keep the English term 'Repo rate' beside its translation"
    ]
    # A Background that never names the term needs none.
    assert translate.term_reasons("Banks lend to each other.", "बैंक", TERMS) == []


# ---------------------------------------------------------------- what is sent


def test_translate_prompt_gets_content_language_and_terms_only():
    v = translate.translate_vars(ENGLISH, "hi", TERMS, "none")
    assert set(v) == translate.TRANSLATE_VAR_KEYS
    assert v["language"] == "Hindi" and v["terms"] == "Repo rate"


def test_judge_gets_english_translation_and_back_translation_only():
    v = translate.judge_vars(ENGLISH, HINDI, BACK, "ta")
    assert set(v) == translate.JUDGE_VAR_KEYS and v["language"] == "Tamil"


def test_the_prompts_fill_every_placeholder():
    for task, vars_ in (
        ("translate", translate.translate_vars(ENGLISH, "zh-CN", TERMS, "none")),
        ("verify_translation", translate.judge_vars(ENGLISH, HINDI, BACK, "ms")),
    ):
        prompt = llm.load_prompt(task)
        assert "{{" not in prompt.system  # only the user section is rendered
        llm.render(prompt.user, vars_)


def test_cloud_translation_request_carries_the_text_only():
    body = translate.build_request(HINDI, "hi")
    assert body == {
        "contents": [HINDI],
        "targetLanguageCode": "en",
        "mimeType": "text/plain",
        "sourceLanguageCode": "hi",
    }
    # Hinglish has no code of its own: detected.
    assert "sourceLanguageCode" not in translate.build_request("kya hua", "hinglish")


def test_the_routes_exist_and_the_judge_never_falls_back():
    assert llm.ROUTES["translate"].primary == "writer_model"
    assert llm.ROUTES["verify_translation"].primary == "judge_model"
    assert llm.ROUTES["verify_translation"].fallback is None


# ---------------------------------------------------------------- keys and versions


def test_the_key_names_the_english_text_and_the_language():
    k = translate.translation_key("a" * 40, ENGLISH, "hi", "v")
    assert k != translate.translation_key("a" * 40, ENGLISH + " ", "hi", "v")
    assert k != translate.translation_key("a" * 40, ENGLISH, "ta", "v")
    assert k != translate.translation_key("b" * 40, ENGLISH, "hi", "v")
    assert len(k) == 40


def test_the_version_gains_the_grounding_rule_only_when_grounding_is_on(grounding_on):
    assert translate.version().endswith("+tr2+cg1")


def test_the_version_without_grounding():
    assert translate.version() == "translate-v1+verify-translation-v1+tr2"


# ---------------------------------------------------------------- Cloud Translation client


def _client(handler) -> translate.CloudTranslateClient:
    client = translate.CloudTranslateClient(
        "proj", http=httpx.AsyncClient(transport=httpx.MockTransport(handler))
    )
    client._auth = lambda: {"Authorization": "Bearer t"}  # type: ignore[method-assign]
    return client


def test_client_reads_a_200():
    def ok(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v3/projects/proj/locations/global:translateText"
        return httpx.Response(200, json={"translations": [{"translatedText": BACK}]})

    assert asyncio.run(_client(ok)({"contents": ["x"]})) == {
        "translations": [{"translatedText": BACK}]
    }


def test_client_retries_one_429_then_reads():
    calls = []

    def flaky(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429)
        return httpx.Response(200, json={"translations": [{"translatedText": BACK}]})

    asyncio.run(_client(flaky)({}))
    assert len(calls) == 2


@pytest.mark.parametrize(
    "handler",
    [
        lambda r: httpx.Response(403, json={"error": "no"}),
        lambda r: httpx.Response(200, content=b"not json"),
        lambda r: httpx.Response(200, json=["a list"]),
    ],
)
def test_client_failures_are_unavailable(handler):
    with pytest.raises(TranslateUnavailable):
        asyncio.run(_client(handler)({}))


def test_back_translate_writes_the_ledger(back, spend):
    result = asyncio.run(translate.back_translate(HINDI, "hi"))
    assert result.text == BACK
    assert result.cost_usd == pytest.approx(len(HINDI) * 20 / 1_000_000)
    assert spend.total == pytest.approx(result.cost_usd)


def test_back_translate_refuses_past_the_budget(back, spend):
    asyncio.run(spend.add(1000.0, 0, 0))
    with pytest.raises(TranslateUnavailable, match="budget"):
        asyncio.run(translate.back_translate(HINDI, "hi"))
    assert back.bodies == []


@pytest.mark.parametrize(
    "answer", [{"translations": []}, {"nope": 1}, {"translations": [{"translatedText": " "}]}]
)
def test_back_translate_bad_answers_are_unavailable(back, answer):
    back.answers = [answer]
    with pytest.raises(TranslateUnavailable):
        asyncio.run(translate.back_translate(HINDI, "hi"))


def test_back_translate_turns_any_error_into_unavailable(back):
    back.answers = [RuntimeError("boom")]
    with pytest.raises(TranslateUnavailable, match="RuntimeError"):
        asyncio.run(translate.back_translate(HINDI, "hi"))


# ---------------------------------------------------------------- one part, end to end


def test_a_faithful_translation_is_verified_first(back):
    fake = TranslateLLM()
    out = run_part(fake)
    assert out.reason == "verified_first" and out.text == HINDI and out.back == BACK
    assert fake.tasks() == ["translate", "verify_translation"]
    assert out.cacheable and out.cost_usd > 0


def test_a_failed_free_check_skips_the_paid_ones_then_the_retry_passes(back):
    wrong = HINDI.replace("25", "50")
    fake = TranslateLLM(translations=[{"text": wrong}, {"text": HINDI}])
    out = run_part(fake)
    assert out.reason == "verified_retry"
    assert len(back.bodies) == 1  # no back-translation for the first, failed draft
    assert "number_not_in_english" in fake.calls[1]["vars"]["feedback"]


def test_the_judge_can_reject_and_two_rejections_show_english(back):
    fake = TranslateLLM(verdicts=[FAIL])
    out = run_part(fake)
    assert out.reason == "rejected_twice" and out.text is None
    assert out.cacheable  # stores no text, so we don't pay again
    assert fake.count("translate") == 2


def test_a_meaning_change_in_the_back_translation_rejects(back):
    back.answers = ["The RBI will raise the repo rate by 25 basis points."]
    out = run_part(TranslateLLM())
    assert out.reason == "rejected_twice"
    assert out.attempts[0].result.meaning_reasons


@pytest.mark.parametrize(
    ("setup", "reason"),
    [
        (lambda f, b: f.script("translate", [llm.BudgetExceeded("x")]), "budget"),
        (lambda f, b: f.script("translate", [llm.LLMUnavailable("x")]), "translate_unavailable"),
        (
            lambda f, b: f.script("verify_translation", [llm.LLMUnavailable("x")]),
            "judge_unavailable",
        ),
        (
            lambda f, b: setattr(b, "answers", [TranslateUnavailable("http 403")]),
            "back_unavailable",
        ),
    ],
)
def test_transient_failures_show_english_and_are_not_cached(back, setup, reason):
    fake = TranslateLLM()
    setup(fake, back)
    out = run_part(fake)
    assert out.reason == reason and out.text is None and not out.cacheable


def test_always_check_runs_every_layer_even_after_a_free_failure(back):
    fake = TranslateLLM(verdicts=[FAIL])
    result = asyncio.run(
        translate.check_translation(
            ENGLISH, HINDI.replace("25", "50"), "hi", TERMS, run=fake, always_check=True
        )
    )
    assert result.free_reasons and result.judge_reasons and result.judged
    assert result.back == BACK


def test_grounding_rejects_an_unsupported_back_translation(back, grounding_on):
    grounding.set_transport(GroundTransport(ground_response((BACK, []))))
    out = run_part(TranslateLLM())
    assert out.reason == "rejected_twice"
    assert out.attempts[0].result.grounding_reasons


def test_grounding_supported_passes_and_unreachable_is_served_not_cached(back, grounding_on):
    t = GroundTransport(ground_response((BACK, [0])))
    grounding.set_transport(t)
    assert run_part(TranslateLLM()).cacheable
    assert t.bodies[0]["facts"] == [{"factText": ENGLISH}]  # the English note only
    grounding.set_transport(GroundTransport(grounding.GroundingUnavailable("http 403")))
    out = run_part(TranslateLLM())
    assert out.verified and not out.cacheable


# ---------------------------------------------------------------- the cached entry


def test_the_entry_holds_content_only_and_is_served_only_for_its_english(back):
    out = run_part(TranslateLLM())
    from datetime import UTC, datetime

    doc = translate.entry(
        out, english_key="k" * 40, english=ENGLISH, span_hash="s", ver="v", now=datetime.now(UTC)
    )
    assert doc["part"] == "translation" and doc["of"] == "restatement"
    assert doc["language"] == "hi" and doc["span_hash"] == "s"
    assert not {"uid", "uid_hash", "band", "thinks_in", "email"} & set(doc)
    assert translate.served_text(doc, ENGLISH) == HINDI
    assert translate.served_text(doc, ENGLISH + " changed") is None
    assert translate.served_text({**doc, "verified": False}, ENGLISH) is None


def test_the_translate_route_has_its_own_timeout_above_the_default():
    assert llm.ROUTES["translate"].timeout_s == 30.0


def test_credentials_load_once_under_concurrent_calls():
    import threading
    import time

    loads = []

    class Creds:
        valid = False
        token = "t"

        def refresh(self, _request):
            time.sleep(0.05)
            self.valid = True

    client = translate.CloudTranslateClient("proj", http=httpx.AsyncClient())

    def fake_default(scopes):
        loads.append(1)
        time.sleep(0.05)
        return Creds(), "proj"

    import google.auth

    original = google.auth.default
    google.auth.default = fake_default
    try:
        threads = [threading.Thread(target=client._auth) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
    finally:
        google.auth.default = original
    assert loads == [1]


def test_a_slow_credential_load_is_unavailable_not_a_crash(monkeypatch):
    import time

    monkeypatch.setattr(translate, "AUTH_DEADLINE_S", 0.05)
    client = translate.CloudTranslateClient("proj", http=httpx.AsyncClient())
    client._auth = lambda: time.sleep(0.3) or {}  # type: ignore[method-assign]
    with pytest.raises(TranslateUnavailable, match="auth timeout"):
        asyncio.run(client({}))


# ---------------------------------------------------------------- refused (no IAM grant yet)


def test_a_403_pauses_translation_so_the_writer_is_not_paid_for_nothing(back):
    back.answers = [TranslateUnavailable("http 403")]
    fake = TranslateLLM()
    first = run_part(fake)
    assert first.reason == "back_unavailable"
    assert first.wasted_usd > 0 and first.cost_usd > 0 and not first.nothing_ran
    assert not translate.available()
    second = run_part(fake)
    assert second.reason == "back_unavailable" and second.nothing_ran  # refunded upstream
    assert fake.count("translate") == 1  # no second writer call


def test_other_failures_do_not_pause(back):
    back.answers = [TranslateUnavailable("timeout")]
    run_part(TranslateLLM())
    assert translate.available()


# ---------------------------------------------------------------- tr2 word checks (gated-run cases)


def test_can_keeps_a_hedge_on_the_back_translation_only():
    # Hindi सकता है covers may/might/could and comes back as "can" (G02, G04).
    assert translate.meaning_reasons("A currency could end inflation.", "It can end it.") == []
    assert translate.meaning_reasons("A currency could end inflation.", "It ends it.")


def test_attribution_word_forms_match_by_stem():
    assert (
        translate.meaning_reasons(
            "A senator said he would wait.", "A senator saying he would wait."
        )
        == []
    )
    assert (
        translate.meaning_reasons("NBER declared a recession.", "NBER declares a recession.") == []
    )
    assert (
        translate.meaning_reasons(
            "Results beat what the company predicted.", "Results beat the company's expectations."
        )
        == []
    )


def test_a_dropped_only_is_caught():
    reasons = translate.meaning_reasons(
        "Only two of the five banks met the target, the report said.",
        "The report said that 2 out of 5 banks met the target.",
    )
    assert [r.split(":")[0] for r in reasons] == ["restriction_dropped"]


def test_short_words_never_stem_into_each_other():
    assert translate.stem("noted") == "noted"  # never "not"
    assert translate.meaning_reasons("It did not rise.", "It rose.") == [
        "negation_dropped: the translation changes a negation; keep the meaning"
    ]
