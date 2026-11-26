"""Pure parts of pre-read questions and "Why would this be true?" (finals w3-reasoning)."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.explain import preread_questions as pq
from app.explain import question_check as qc
from app.explain import why_true as wt
from app.explain.grounding import GroundedClaim, GroundingResult
from app.explain.inputs import sha1
from app.explain.reasoning_router import main_domain, suggest_ids
from app.ingest.models import StoredParagraph
from tests.test_scorer import GRAPH, demand, doc

P0 = "The central bank kept rates on hold on Friday. It said inflation was still above target."
P1 = "Economists expect prices to ease next year. New steel capacity comes online in March."
P2 = "Analysts said the decision may weigh on bank shares. Bank shares fell 2% after the news."


def article(content_id="art"):
    paras = [StoredParagraph(id=f"p{i}", text=t, structure=0.0) for i, t in enumerate([P0, P1, P2])]
    return doc(
        [
            demand("d1", "c_inflation", pid="p0", salience=0.9),
            demand("d2", "c_bond", pid="p2", salience=0.6),
            demand("d3", "c_ebitda", pid="p1", salience=0.3),
        ],
        paras,
        content_id=content_id,
    )


def grounded(*facts_per_claim, passed=True) -> GroundingResult:
    return GroundingResult(
        0.9,
        tuple(
            GroundedClaim(f"claim {i}", 0.9, passed, tuple(facts))
            for i, facts in enumerate(facts_per_claim)
        ),
    )


# ---------------------------------------------------------------- question checker


@pytest.mark.parametrize(
    "question",
    [
        "Is it true that rates were kept on hold?",
        "What proves the bank's decision was correct?",
        "Which forecast turned out to be wrong?",
        "How was the claim fact-checked by the paper?",
        "Was the minister's statement accurate, according to the article?",
        "Clearly the bank had no choice, but why did it wait?",
    ],
)
def test_a_verdict_word_rejects_the_question(question):
    assert any(r.startswith("verdict_word") for r in qc.shape_reasons(question, P0))


@pytest.mark.parametrize(
    "question, reason",
    [
        ("What did the bank decide", "not_one_question"),
        ("What did the bank decide? Why?", "not_one_question"),
        ("Why?", "length"),
        ("Rates are high, isn't it?", "leading"),
        ("Why did shares fall 5% after the news?", "number_not_in_source"),
        ("What does www.example.com say about rates?", "link"),
    ],
)
def test_shape_rules(question, reason):
    assert any(r.startswith(reason) for r in qc.shape_reasons(question, P2))


def test_a_plain_question_with_a_number_from_the_source_passes():
    assert qc.shape_reasons("Why did bank shares fall 2% after the news?", P2) == []


def test_the_frozen_set_good_cases_all_pass_the_word_list():
    path = Path(__file__).parents[1] / "evals" / "cases" / "question_check.jsonl"
    cases = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    assert len(cases) == 28
    good = [c for c in cases if c["expect"] == "pass"]
    assert len(good) == 4
    for c in good:
        assert qc.shape_reasons(c["question"], c["source"]) == [], c["id"]


# ---------------------------------------------------------------- pre-read


def test_find_verbatim_returns_the_articles_own_text_and_ignores_only_whitespace():
    found = pq.find_verbatim("It said  inflation was\nstill above target.", [P1, P0])
    assert found == (1, "It said inflation was still above target.")
    assert pq.find_verbatim("It said inflation is still above target.", [P0]) is None
    assert pq.find_verbatim("kept rates", [P0]) is None  # under the minimum length


def test_find_verbatim_treats_curly_and_straight_quotes_as_different():
    text = "The minister said “growth will hold” this year, officials added."
    assert pq.find_verbatim('The minister said "growth will hold" this year', [text]) is None


def test_grounded_in_needs_every_claim_supported_and_the_answers_paragraph_cited():
    assert pq.grounded_in(grounded([0], [0, 2]), 0)
    assert not pq.grounded_in(grounded([2]), 0)  # cited elsewhere only
    assert not pq.grounded_in(grounded([0], passed=False), 0)


def test_prompt_vars_carry_article_text_only_and_respect_the_limits():
    d = article()
    assert set(pq.prompt_vars(d)) == pq.PROMPT_VAR_KEYS
    assert pq.prompt_vars(d)["paragraphs"].startswith("[1] The central bank")
    long = doc([], [StoredParagraph(id=f"p{i}", text="x" * 1000, structure=0.0) for i in range(99)])
    assert len(pq.prompt_vars(long)["paragraphs"]) <= pq.MAX_PROMPT_CHARS + 200


def _entry(d, questions):
    outcome = pq.Outcome(tuple(pq.Kept(q, "a", s, pid) for q, s, pid in questions))
    return pq.entry(outcome, d, datetime.now(UTC))


def test_servable_rechecks_every_sentence_and_the_fingerprint_on_a_cache_hit():
    d = article()
    good = [
        (
            "What does the bank say about inflation?",
            "It said inflation was still above target.",
            "p0",
        ),
        (
            "What do economists expect next year?",
            "Economists expect prices to ease next year.",
            "p1",
        ),
    ]
    assert pq.servable(_entry(d, good), d) == [q for q, _, _ in good]
    # One answer sentence gone from its paragraph: fewer than two left, so none.
    gone = [*good[:1], ("What else?", "A sentence no longer there at all.", "p1")]
    assert pq.servable(_entry(d, gone), d) == []
    # Re-ingested text: a different fingerprint means a rebuild.
    changed = article()
    changed.paragraphs[2] = StoredParagraph(id="p2", text="New text.", structure=0.0)
    assert pq.servable(_entry(d, good), changed) is None
    stale = _entry(d, good) | {"version": "old"}
    assert pq.servable(stale, d) is None


def test_servable_drops_a_stored_question_with_a_verdict_word():
    d = article()
    rows = [
        ("Is the bank right about inflation?", "It said inflation was still above target.", "p0"),
        (
            "What do economists expect next year?",
            "Economists expect prices to ease next year.",
            "p1",
        ),
        (
            "What did the bank decide on Friday?",
            "The central bank kept rates on hold on Friday.",
            "p0",
        ),
    ]
    assert pq.servable(_entry(d, rows), d) == [rows[1][0], rows[2][0]]


def test_the_cache_entry_holds_no_reader_field():
    entry = _entry(article(), [("Q?", "It said inflation was still above target.", "p0")])
    assert set(entry) == {
        "content_id", "version", "fingerprint", "questions", "dropped", "cost_usd", "model",
        "created_at",
    }  # fmt: skip


# ---------------------------------------------------------------- why-true claims


def test_a_selection_claim_is_the_whole_sentences_it_touches():
    d = article()
    claim = wt.claim_from_selection(d, "p2", 4, 10)  # inside "said"
    assert (
        claim is not None and claim.text == "Analysts said the decision may weigh on bank shares."
    )
    both = wt.claim_from_selection(d, "p2", 40, 60)
    assert both is not None and both.text == P2
    assert wt.claim_from_selection(d, "p2", 10, 5) is None
    assert wt.claim_from_selection(d, "p9", 0, 5) is None
    assert wt.claim_from_selection(d, "p2", 0, len(P2) + 1) is None


def _note(d, **over):
    return {
        "part": "restatement", "verified": True, "content_id": d.content_id, "paragraph_id": "p0",
        "mode": "paragraph", "author_says": "The bank held rates, citing inflation.",
    } | over  # fmt: skip


def test_a_note_claim_needs_a_verified_restatement_of_this_article():
    d = article()
    assert wt.claim_from_note(d, _note(d)) is not None
    assert wt.claim_from_note(d, _note(d, verified=False)) is None
    assert wt.claim_from_note(d, _note(d, part="background")) is None
    assert wt.claim_from_note(d, _note(d, content_id="other")) is None
    assert wt.claim_from_note(d, _note(d, paragraph_id="p9")) is None
    assert wt.claim_from_note(d, None) is None


def test_paragraph_mode_excludes_the_whole_paragraph_and_span_mode_only_its_sentence():
    d = article()
    para = wt.claim_from_note(d, _note(d))
    assert para is not None
    assert all(c.paragraph_id != "p0" for c in wt.candidates(d, para))
    span_hash = sha1(f"{d.content_id}|p0|inflation")
    d.paragraphs[0] = StoredParagraph(
        id="p0",
        text="Rates were held on Friday by the bank. It said inflation was high.",
        structure=0,
    )
    span = wt.claim_from_note(d, _note(d, mode="span", span_hash=span_hash))
    assert span is not None
    texts = [c.text for c in wt.candidates(d, span)]
    assert "Rates were held on Friday by the bank." in texts
    assert "It said inflation was high." not in texts


def test_near_copies_of_the_claim_never_reach_the_shortlist():
    texts = ["The bank held rates, citing inflation today.", "Economists expect prices to ease."]
    claim = "The bank held rates, citing inflation."
    # By cosine (embeddings), and by word overlap when the scores aren't cosines.
    assert wt.shortlist(texts, [0.95, 0.7], claim, [], cosine=True) == [1]
    assert wt.shortlist(texts, [0.9, 0.1], claim, [], cosine=False) == [1]
    # A repeat of an excluded sentence is a near-copy too.
    assert wt.shortlist(texts[1:], [0.5], "Something else entirely here.", texts[1:], True) == []


def test_the_selector_sees_numbered_sentences_and_its_numbers_map_back():
    assert wt.numbered(["A one.", "B two."]) == "[1] A one.\n[2] B two."
    short = [4, 7, 2]  # number n is candidate short[n - 1]
    sel = wt.Selection(picks=[
        wt.Pick(index=2, relation="reason"), wt.Pick(index=9, relation="source"),
        wt.Pick(index=2, relation="evidence"), wt.Pick(index=1, relation="evidence"),
    ])  # fmt: skip
    assert wt.picked(sel, short) == [7, 4]  # out of range and repeats dropped


def test_the_selection_schema_holds_numbers_only():
    with pytest.raises(ValueError):
        wt.Selection.model_validate({"picks": [{"index": 1, "relation": "reason", "text": "x"}]})
    with pytest.raises(ValueError):
        wt.Selection.model_validate({"picks": [{"index": 1, "relation": "true"}]})


def test_verbatim_keeps_only_article_text_within_the_evidence_limits():
    d = article()
    assert wt.verbatim(["Bank shares fell 2% after the news.", "Made up.", "x" * 400], d) == [
        "Bank shares fell 2% after the news."
    ]


def test_a_why_cache_hit_is_served_only_while_every_sentence_is_in_the_article():
    d = article()
    claim = wt.claim_from_note(d, _note(d))
    assert claim is not None
    ok = wt.Result(("Bank shares fell 2% after the news.",), "ok", True)
    entry = wt.entry(d, claim, ok, datetime.now(UTC))
    assert wt.servable(entry, d) == ok
    assert wt.servable(entry | {"sentences": ["Not in it."]}, d) is None
    assert wt.servable(entry | {"version": "old"}, d) is None
    assert wt.servable(entry | {"status": "unavailable"}, d) is None
    changed = article()
    changed.paragraphs[1] = StoredParagraph(id="p1", text="New.", structure=0.0)
    assert wt.servable(entry, changed) is None


def test_a_stored_follow_up_is_rechecked_by_the_word_list():
    assert wt.stored_follow_up({"follow_up_done": False}) == (False, None)
    assert wt.stored_follow_up({"follow_up_done": True, "follow_up": "Is it true?"}) == (True, None)
    q = "What would need to hold for the forecast?"
    assert wt.stored_follow_up({"follow_up_done": True, "follow_up": q}) == (True, q)


# ---------------------------------------------------------------- router pure parts


def test_main_domain_is_the_most_salient_linked_concepts_domain():
    assert main_domain(article(), GRAPH) == "economics"  # c_inflation at 0.9
    assert main_domain(doc([demand("d9", None)]), GRAPH) is None
    assert main_domain(doc([]), GRAPH) is None


def test_suggest_ids_are_the_key_claims_one_per_paragraph_up_to_the_cap():
    d = article()
    assert suggest_ids(d, 2) == ["d1", "d2", "para:p0", "para:p2"]  # d3 is under 0.5
    assert suggest_ids(d, 1) == ["d1", "para:p0"]
    assert suggest_ids(d, 0) == []
