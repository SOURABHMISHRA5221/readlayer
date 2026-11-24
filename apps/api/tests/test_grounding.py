"""Check Grounding (finals w1-verifier): what is sent, how the answer is read, the evidence it
gives, and the call itself against a scripted HTTP transport. No network."""

import logging

import httpx
import pytest

from app import config
from app.explain import grounding
from app.explain.grounding import GroundingUnavailable

PARAGRAPH = "Analysts said the curve may invert soon. Rates were 4 per cent."
SENTENCES = ["Analysts said the curve may invert soon.", "Rates were 4 per cent."]
FACTS = [PARAGRAPH, *SENTENCES]


def response(*claims: tuple[str, list[int]], required: bool = True) -> dict:
    """An API answer: each claim with the facts it cites (indices into the request's facts)."""
    cited = sorted({f for _, facts in claims for f in facts})
    chunks = [{"chunkText": "…", "source": str(f)} for f in cited]
    return {
        "supportScore": 0.9,
        "citedChunks": chunks,
        "claims": [
            {
                "claimText": text,
                "citationIndices": [cited.index(f) for f in facts],
                "groundingCheckRequired": required,
                "score": 0.95 if facts else 0.05,
            }
            for text, facts in claims
        ],
    }


class Transport:
    def __init__(self, *answers) -> None:
        self.answers = list(answers)
        self.bodies: list[dict] = []

    async def __call__(self, body: dict) -> dict:
        self.bodies.append(body)
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        return answer


# ---------------------------------------------------------------- the request


def test_the_request_carries_content_only_and_nothing_else():
    body = grounding.build_request("The curve may invert.", FACTS)
    assert set(body) == {"answerCandidate", "facts", "groundingSpec"}  # no userLabels, no ids
    assert all(set(f) == {"factText"} for f in body["facts"])
    assert body["groundingSpec"] == {"citationThreshold": 0.6, "enableClaimLevelScore": True}


def test_the_request_respects_the_api_limits():
    body = grounding.build_request("a", ["x" * 20_000] * 300)
    assert len(body["facts"]) == 200 and len(body["facts"][0]["factText"]) == 10_000


def test_restatement_facts_are_the_paragraph_then_its_sentences():
    assert grounding.restatement_facts(PARAGRAPH) == FACTS
    assert grounding.restatement_facts("One sentence only.") == ["One sentence only."]


# ---------------------------------------------------------------- reading the answer


def test_a_claim_is_supported_only_when_the_whole_paragraph_is_cited():
    result = grounding.parse(
        response(("with paragraph", [0, 1]), ("sentence only", [2]), ("nothing", [])),
        require_fact=0,
    )
    assert [c.supported for c in result.claims] == [True, False, False]
    assert not result.passed
    assert result.unsupported == ("sentence only", "nothing")
    assert result.claims[0].facts == (0, 1)


def test_without_a_required_fact_any_citation_supports():
    result = grounding.parse(response(("a", [1]), ("b", [])), require_fact=None)
    assert [c.supported for c in result.claims] == [True, False]


def test_claims_that_need_no_check_are_left_out():
    answer = response(("Here is what it says.", []), required=False)
    answer["claims"].append(response(("real claim", [0]))["claims"][0])
    answer["citedChunks"] = [{"source": "0"}]
    result = grounding.parse(answer, require_fact=0)
    assert [c.text for c in result.claims] == ["real claim"] and result.passed


@pytest.mark.parametrize(
    "answer",
    [{}, {"claims": []}, response(("filler", []), required=False)],
    ids=["empty", "no claims", "nothing needed checking"],
)
def test_nothing_checked_is_not_a_pass(answer):
    with pytest.raises(GroundingUnavailable):
        grounding.parse(answer, require_fact=0)


def test_a_broken_citation_index_supports_nothing():
    answer = response(("claim", [0]))
    answer["claims"][0]["citationIndices"] = [7]
    assert not grounding.parse(answer, require_fact=0).passed


# ---------------------------------------------------------------- evidence


def test_evidence_is_the_cited_sentences_in_article_order_without_the_paragraph():
    result = grounding.parse(response(("b", [0, 2]), ("a", [0, 1])), require_fact=0)
    assert grounding.evidence(result, FACTS) == tuple(SENTENCES)


def test_a_one_sentence_paragraph_is_its_own_evidence():
    result = grounding.parse(response(("a", [0])), require_fact=0)
    assert grounding.evidence(result, ["One sentence only."]) == ("One sentence only.",)


def test_no_evidence_from_a_failed_check_or_when_only_the_paragraph_is_cited():
    failed = grounding.parse(response(("a", [0, 1]), ("b", [])), require_fact=0)
    assert grounding.evidence(failed, FACTS) == ()
    whole = grounding.parse(response(("a", [0])), require_fact=0)
    assert grounding.evidence(whole, FACTS) == ()


def test_evidence_is_capped_and_overlong_sentences_are_left_out():
    facts = ["p", "s1", "s2", "x" * 301, "s4", "s5"]
    result = grounding.parse(response(("a", [0, 1, 2, 3, 4, 5])), require_fact=0)
    assert grounding.evidence(result, facts) == ("s1", "s2", "s4")


def test_stored_evidence_is_served_only_while_it_is_still_in_the_paragraph():
    stored = [SENTENCES[0], "A sentence the article no longer has.", 7, "x" * 400]
    assert grounding.servable_evidence(stored, PARAGRAPH) == [SENTENCES[0]]
    assert grounding.servable_evidence(None, PARAGRAPH) == []


def test_records_keep_the_citations_and_the_background_record_holds_no_text():
    result = grounding.parse(response(("claim", [0, 1])), require_fact=0)
    record = grounding.restatement_record(result, (SENTENCES[0],))
    assert record["status"] == "passed" and record["rule"] == grounding.RULE_VERSION
    assert record["claims"] == [{"text": "claim", "score": 0.95, "facts": [0, 1]}]
    assert record["evidence"] == [SENTENCES[0]]
    background = grounding.background_record(result)
    assert background["status"] == "recorded"
    assert background["claims"] == [{"supported": True, "score": 0.95}]


def test_cost_is_per_thousand_answer_characters():
    assert grounding.cost_of("x" * 2000) == pytest.approx(0.0015)


# ---------------------------------------------------------------- the call


async def test_check_records_cost_and_latency_in_the_ledger(spend):
    transport = Transport(response(("claim", [0, 1])))
    result = await grounding.check("x" * 1000, FACTS, require_fact=0, transport=transport)
    assert result.passed and result.cost_usd == pytest.approx(0.00075)
    assert result.latency_ms >= 0
    assert spend.total == pytest.approx(0.00075) and spend.calls == 1
    assert transport.bodies[0]["answerCandidate"] == "x" * 1000


async def test_check_is_skipped_once_the_daily_budget_is_reached(spend, settings):
    spend.total = settings.llm_daily_budget_usd
    transport = Transport(response(("claim", [0])))
    with pytest.raises(GroundingUnavailable, match="budget"):
        await grounding.check("a", FACTS, require_fact=0, settings=settings, transport=transport)
    assert transport.bodies == []


async def test_a_failure_is_logged_with_a_reason_code_and_no_text(spend, caplog):
    transport = Transport(GroundingUnavailable("http 503"))
    with (
        caplog.at_level(logging.WARNING, logger="app.explain.grounding"),
        pytest.raises(GroundingUnavailable),
    ):
        await grounding.check("SECRET ANSWER", FACTS, require_fact=0, transport=transport)
    record = next(r for r in caplog.records if r.message == "check grounding unavailable")
    assert record.reason == "http 503"
    assert "SECRET ANSWER" not in repr(record.__dict__) and PARAGRAPH not in repr(record.__dict__)


async def test_an_empty_answer_is_never_sent(spend):
    transport = Transport(response(("claim", [0])))
    with pytest.raises(GroundingUnavailable):
        await grounding.check("  ", FACTS, require_fact=0, transport=transport)
    assert transport.bodies == []


# ---------------------------------------------------------------- the HTTP client


def client_for(handler) -> grounding.CheckGroundingClient:
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    client = grounding.CheckGroundingClient("test-project", http=http)
    # No ADC in tests: a person's credentials, which also name the project to bill.
    client._auth = lambda: {"Authorization": "Bearer token", "X-Goog-User-Project": "test-project"}
    return client


async def test_the_client_posts_to_the_global_default_config_with_the_quota_project():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"], seen["headers"] = str(request.url), request.headers
        return httpx.Response(200, json={"supportScore": 1.0})

    assert await client_for(handler)({"answerCandidate": "a"}) == {"supportScore": 1.0}
    assert seen["url"] == (
        "https://discoveryengine.googleapis.com/v1/projects/test-project/locations/global"
        "/groundingConfigs/default_grounding_config:check"
    )
    assert seen["headers"]["x-goog-user-project"] == "test-project"
    assert seen["headers"]["authorization"] == "Bearer token"


async def test_the_client_retries_once_on_a_busy_or_failing_server():
    statuses = [429, 200]

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(statuses.pop(0), json={"ok": True})

    assert await client_for(handler)({}) == {"ok": True}
    assert statuses == []


@pytest.mark.parametrize("status", [403, 503])
async def test_the_client_gives_up_with_a_status_code_only(status):
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status, text="details that must not leak")

    with pytest.raises(GroundingUnavailable) as exc:
        await client_for(handler)({})
    assert str(exc.value) == f"http {status}"


async def test_a_network_error_becomes_unavailable():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom", request=request)

    with pytest.raises(GroundingUnavailable, match="ConnectError"):
        await client_for(handler)({})


async def test_a_200_that_is_not_json_becomes_unavailable():
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>proxy error</html>")

    with pytest.raises(GroundingUnavailable, match="unreadable response"):
        await client_for(handler)({})


@pytest.mark.parametrize(
    ("service_account", "billed"),
    [(False, True), (True, False)],
    ids=["a person's credentials", "a service account"],
)
def test_only_a_persons_credentials_name_the_project_to_bill(monkeypatch, service_account, billed):
    import google.auth
    from google.oauth2 import credentials
    from google.oauth2 import service_account as sa

    kind = sa.Credentials if service_account else credentials.Credentials
    creds = kind.__new__(kind)
    creds.token, creds.expiry = "t", None
    monkeypatch.setattr(kind, "valid", property(lambda self: True))
    monkeypatch.setattr(google.auth, "default", lambda scopes: (creds, "p"))
    headers = grounding.CheckGroundingClient("test-project")._auth()
    assert headers["Authorization"] == "Bearer t"
    assert ("X-Goog-User-Project" in headers) is billed


# ---------------------------------------------------------------- nothing but "unavailable"


class BrokenLedger:
    def __init__(self, fail_on: str) -> None:
        self.fail_on = fail_on

    async def get_today(self) -> float:
        if self.fail_on == "read":
            raise RuntimeError("firestore down: SECRET DETAIL")
        return 0.0

    async def add(self, *_args, **_kwargs) -> None:
        if self.fail_on == "write":
            raise RuntimeError("firestore down: SECRET DETAIL")


@pytest.mark.parametrize(
    "answer",
    [
        ValueError("boom SECRET DETAIL"),
        "not a dict",
        {"supportScore": "high", "claims": ["not an object"]},
    ],
    ids=["transport raises", "not an object", "malformed claim"],
)
async def test_any_failure_of_the_call_is_only_ever_unavailable(spend, caplog, answer):
    transport = Transport(answer)
    with (
        caplog.at_level(logging.WARNING, logger="app.explain.grounding"),
        pytest.raises(GroundingUnavailable) as exc,
    ):
        await grounding.check("answer", FACTS, require_fact=0, transport=transport)
    assert "SECRET DETAIL" not in str(exc.value)
    assert "SECRET DETAIL" not in repr([r.__dict__ for r in caplog.records])


def test_unreadable_citations_support_nothing():
    answer = {"claims": [{"claimText": "c", "citationIndices": "oops"}], "citedChunks": "oops"}
    result = grounding.parse(answer, require_fact=0)
    assert not result.passed and result.claims[0].facts == ()


async def test_a_non_numeric_support_score_is_read_as_zero_not_an_error():
    answer = response(("claim", [0]))
    answer["supportScore"] = "high"
    assert grounding.parse(answer, require_fact=0).support_score == 0.0


@pytest.mark.parametrize("fail_on", ["read", "write"])
async def test_a_ledger_failure_is_unavailable_too(caplog, fail_on):
    from app import llm

    llm.set_spend_store(BrokenLedger(fail_on))
    try:
        with (
            caplog.at_level(logging.WARNING, logger="app.explain.grounding"),
            pytest.raises(GroundingUnavailable, match="RuntimeError"),
        ):
            transport = Transport(response(("claim", [0])))
            await grounding.check("answer", FACTS, require_fact=0, transport=transport)
    finally:
        llm.set_spend_store(None)
    assert "SECRET DETAIL" not in repr([r.__dict__ for r in caplog.records])


async def test_a_call_that_outlasts_the_deadline_is_unavailable(spend, monkeypatch):
    import asyncio

    async def slow(_body: dict) -> dict:
        await asyncio.sleep(1)
        return response(("claim", [0]))

    monkeypatch.setattr(grounding, "TOTAL_DEADLINE_S", 0.01)
    with pytest.raises(GroundingUnavailable, match="timeout"):
        await grounding.check("answer", FACTS, require_fact=0, transport=slow)


def test_the_setting_is_off_unless_asked_for(monkeypatch):
    assert config.Settings(_env_file=None).grounding_check_enabled is False
    monkeypatch.setenv("GROUNDING_CHECK_ENABLED", "true")
    assert config.Settings(_env_file=None).grounding_check_enabled is True
