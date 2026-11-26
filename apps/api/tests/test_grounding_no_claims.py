"""Claim-free notes and Check Grounding (finals w3-reasoning, Sourabh 26 Nov; w2-evals' finding).

A note with no factual claim ("The author lists four factors…", a heading) gets back a claims list
where no claim needs checking. That is "nothing to check", not an outage: once the judge passes the
note it is cached like any verified note. A real "unavailable" (timeout, error, empty or malformed
answer) is still never cached. The response shape is the one the live API returned on 26 Nov.
"""

import pytest

from app.explain import grounding, preread_questions
from app.explain.grounding import GroundingUnavailable, NothingToCheck
from tests.test_explain_grounding import (  # noqa: F401 (fixtures)
    SAYS,
    SUPPORTED,
    TEXT,
    ask,
    client,
    fake,
    ground,
    on,
    part,
)
from tests.test_reasoning_pure import article

CLAIMLESS = {"claims": [{"startPos": 0, "endPos": 40, "claimText": SAYS,
                         "groundingCheckRequired": False}]}  # fmt: skip


def test_an_answer_whose_claims_all_need_no_check_is_nothing_to_check():
    with pytest.raises(NothingToCheck):
        grounding.parse(CLAIMLESS, require_fact=0)
    assert issubclass(NothingToCheck, GroundingUnavailable)  # every old caller still holds


@pytest.mark.parametrize(
    "answer", [{"claims": []}, {}, {"claims": "x"}], ids=["empty list", "no claims", "malformed"]
)
def test_an_empty_or_malformed_answer_is_still_unavailable_not_nothing_to_check(answer):
    with pytest.raises(GroundingUnavailable) as exc:
        grounding.parse(answer, require_fact=0)
    assert not isinstance(exc.value, NothingToCheck)


def test_a_claim_free_note_the_judge_passed_is_cached(on, client, fake, docs):  # noqa: F811
    ground(CLAIMLESS)
    first = ask(client).json()
    assert first["kind"] == "verified" and first["author_says"] == SAYS and first["cached"] is False
    assert first["evidence"] == []  # nothing factual was cited
    stored = part(docs, "restatement")
    assert stored["grounding"] == {"status": "no_claims", "rule": grounding.RULE_VERSION,
                                   "evidence": []}  # fmt: skip
    second = ask(client).json()
    assert second["cached"] is True and fake.count("restate") == 1


@pytest.mark.parametrize(
    "outage",
    [GroundingUnavailable("timeout"), GroundingUnavailable("http 503"), {"claims": []}],
    ids=["timeout", "error", "empty answer"],
)
def test_a_real_outage_is_still_never_cached(on, client, fake, docs, outage):  # noqa: F811
    ground(outage, SUPPORTED)
    first = ask(client).json()
    assert first["kind"] == "verified" and first["cached"] is False
    assert not [p for p, d in docs.docs.items()
                if p.startswith("explanations/") and d["part"] == "restatement"]  # fmt: skip
    second = ask(client).json()  # the full check now, then cached
    assert second["cached"] is False and fake.count("restate") == 2
    assert part(docs, "restatement")["grounding"]["status"] == "passed"


async def test_a_preread_answer_with_nothing_to_check_is_dropped_but_cacheable(monkeypatch):
    from app import llm
    from tests.fakes import meta

    draft = {"questions": [{
        "question": "What does the bank say about inflation in its statement?",
        "answer_sentence": "It said inflation was still above target.",
        "answer": "The author mentions inflation.",
    }]}  # fmt: skip

    async def run(task, schema, prompt_vars, **_):
        return llm.LLMResult(schema.model_validate(draft), meta("m", 0.001, task))

    async def nothing(*_a, **_k):
        raise NothingToCheck("no claim needs checking")

    async def never(*_a):
        raise AssertionError("the judge is not reached")

    monkeypatch.setattr(llm, "run_with_meta", run)
    out = await preread_questions.build(
        article(), ground=nothing, check_question=never, grounding_on=True
    )
    assert out.questions == () and out.dropped == {"not_grounded": 1} and out.cacheable is True


def test_the_fixture_paragraph_is_the_explain_tests_one():
    assert TEXT.startswith("Analysts said")
