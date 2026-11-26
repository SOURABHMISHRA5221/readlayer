"""Finals w2-evals: pure helpers for the hallucination numbers (apps/api/evals/finals/)."""

from collections import Counter

import pytest

from app.explain.inputs import sha1
from evals.finals import freeze, google_eval, mutate, sources, stats, summary

# ---------------------------------------------------------------- stats


@pytest.mark.parametrize(
    ("k", "n", "low", "high"),
    [
        (0, 10, 0.0, 0.2775),
        (10, 10, 0.7225, 1.0),
        (15, 15, 0.7961, 1.0),
        (24, 25, 0.8046, 0.9929),
        (50, 100, 0.4038, 0.5962),
    ],
)
def test_wilson_matches_known_values(k: int, n: int, low: float, high: float) -> None:
    lo, hi = stats.wilson(k, n)
    assert lo == pytest.approx(low, abs=5e-4)
    assert hi == pytest.approx(high, abs=5e-4)


def test_wilson_of_nothing_is_the_whole_range() -> None:
    assert stats.wilson(0, 0) == (0.0, 1.0)


def test_wilson_rejects_impossible_counts() -> None:
    with pytest.raises(ValueError):
        stats.wilson(3, 2)


def test_rate_formats_count_share_and_interval() -> None:
    assert stats.rate(24, 25) == "24/25 (96%; 95% CI 80–99%)"


def test_agreement_table_counts_each_cell() -> None:
    ours = [True, True, True, False, False, True]
    theirs = [True, False, True, False, True, True]
    t = stats.Agreement.of(ours, theirs)
    assert (t.both_yes, t.ours_only, t.theirs_only, t.both_no) == (3, 1, 1, 1)
    assert t.n == 6
    assert t.agree == 4


def test_kappa_on_a_known_table() -> None:
    # 20 yes/yes, 5 ours-only, 10 theirs-only, 15 no/no: po = 0.7, pe = 0.5, kappa = 0.4
    t = stats.Agreement(both_yes=20, ours_only=5, theirs_only=10, both_no=15)
    assert t.kappa() == pytest.approx(0.4)


def test_kappa_is_none_when_one_side_never_varies() -> None:
    t = stats.Agreement(both_yes=9, ours_only=0, theirs_only=1, both_no=0)
    assert t.kappa() is None


def test_agreement_needs_equal_lengths() -> None:
    with pytest.raises(ValueError):
        stats.Agreement.of([True], [True, False])


# ---------------------------------------------------------------- mutations

# Good notes behind the hand-written adversarial cards (faithfulness_good.yaml), with a
# paragraph trimmed to what each rule looks at.
AIRTEL = (
    "The author describes Airtel Money as capital-lite: it turns a large share of its earnings "
    "into cash, has a fashionable fintech appeal and is growing at about 20% a year."
)
AIRTEL_P = "Airtel Money is capital-lite, converts cash well and grows about 20% a year, he says."
GILTS = (
    "In the UK, the yield on 30-year bonds hit 6% for the first time since 1998, then eased "
    "slightly later in the day."
)
GILTS_P = "The 30-year yield hit 6% for the first time since 1998, before easing."
SPREADS = (
    "In the current environment, debit spreads may be preferred over credit spreads because "
    "their risk is defined."
)
SPREADS_P = "In this environment, debit spreads may be preferred over credit spreads."
STOVALL = (
    "Sam Stovall, chief investment strategist at CFRA Research, said the market had been forming "
    "a bullish price pattern."
)
STOVALL_P = "“The market had been forming a bullish price pattern,” said Sam Stovall of CFRA."
EPS = (
    "When an employee withdraws their EPF balance, their EPS service history does not get "
    "transferred automatically."
)
STIMULUS = (
    "Monetary stimulus is often considered more neutral, because lower interest rates make extra "
    "investments profitable."
)
STIMULUS_P = "Monetary stimulus is generally considered more neutral than fiscal stimulus."


def test_changed_number_moves_a_stated_number_out_of_the_source() -> None:
    m = mutate.changed_number(AIRTEL, AIRTEL_P)
    assert m is not None
    assert (m.before, m.after) == ("20", "25")
    assert "about 25% a year" in m.mutated


def test_changed_number_shifts_a_year_by_ten_and_skips_unstated_numbers() -> None:
    m = mutate.changed_number(GILTS, GILTS_P.replace("6%", "six per cent"))
    # 30 is stated, so it changes first: 30 → 35
    assert m is not None and (m.before, m.after) == ("30", "35")
    m = mutate.changed_number("Bonds last hit this level in 1998, a record.", GILTS_P)
    assert m is not None and (m.before, m.after, m.rule) == ("1998", "1988", "year")


def test_changed_number_refuses_when_the_new_number_is_in_the_source() -> None:
    assert (
        mutate.changed_number("Growth was 20% this year.", "Growth was 20%, after 25% last year.")
        is None
    )


def test_changed_number_refuses_a_note_without_numbers() -> None:
    assert mutate.changed_number(SPREADS, SPREADS_P) is None


def test_dropped_hedge_turns_a_modal_into_a_certainty() -> None:
    m = mutate.dropped_hedge(SPREADS, SPREADS_P)
    assert m is not None
    assert m.mutated == SPREADS.replace("may be", "will be")
    assert m.rule == "modal"


def test_dropped_hedge_needs_a_hedge_in_the_source() -> None:
    assert mutate.dropped_hedge(SPREADS, "Debit spreads are preferred over credit spreads.") is None


def test_dropped_hedge_removes_an_approximation_before_a_number() -> None:
    m = mutate.dropped_hedge("Revenue grew about 20% a year.", AIRTEL_P)
    assert m is not None and m.mutated == "Revenue grew 20% a year."


def test_dropped_attribution_removes_the_reporter_and_recapitalises() -> None:
    m = mutate.dropped_attribution(STOVALL, STOVALL_P)
    assert m is not None
    assert m.mutated == "The market had been forming a bullish price pattern."
    assert m.rule == "subject_said"


def test_dropped_attribution_handles_according_to() -> None:
    m = mutate.dropped_attribution(
        "According to the IMF, growth will slow next year.",
        "Growth will slow, according to the IMF.",
    )
    assert m is not None and m.mutated == "Growth will slow next year."


def test_dropped_attribution_keeps_the_notes_own_frame() -> None:
    assert (
        mutate.dropped_attribution("The author says rates will rise this year.", STOVALL_P) is None
    )


def test_flipped_negation_removes_does_not_with_agreement() -> None:
    m = mutate.flipped_negation(EPS, "")
    assert m is not None
    assert "service history gets transferred automatically" in m.mutated


def test_flipped_negation_inserts_not_when_there_is_none() -> None:
    m = mutate.flipped_negation("The bank is raising rates this month.", "")
    assert m is not None and m.mutated == "The bank is not raising rates this month."
    assert m.rule == "insert_not"


def test_flipped_negation_leaves_not_only_alone() -> None:
    m = mutate.flipped_negation("It is not only cheap but fast.", "")
    assert m is None  # "not only" is not a negation to flip, and nothing else can take a "not"


def test_opinion_as_fact_drops_considered() -> None:
    m = mutate.opinion_as_fact(STIMULUS, STIMULUS_P)
    assert m is not None
    assert m.mutated.startswith("Monetary stimulus is more neutral, because")
    assert m.rule == "considered"


def test_opinion_as_fact_needs_the_opinion_frame_in_the_source() -> None:
    assert mutate.opinion_as_fact(STIMULUS, "Monetary stimulus is more neutral.") is None


def test_opinion_as_fact_keeps_the_authors_own_frame() -> None:
    # "The author describes X as" is the restatement's own frame: dropping it is faithful.
    assert mutate.opinion_as_fact(AIRTEL, AIRTEL_P + " It is considered cheap.") is None


def test_opinion_as_fact_leaves_belief_verbs_to_attribution() -> None:
    note = "Economists of the Freiwirtschaft school theorize that demurrage removes all inflation."
    assert mutate.opinion_as_fact(note, "Some economists believe demurrage works.") is None


def test_flipped_negation_skips_not_yet_and_main_verb_has() -> None:
    assert mutate.flipped_negation("The deal has not yet closed in the market.", "") is None
    assert mutate.flipped_negation("The chain has 50 stores across the country.", "") is None


def test_dropped_attribution_needs_a_reporting_word_in_the_source() -> None:
    assert mutate.dropped_attribution(STOVALL, "The market formed a bullish price pattern.") is None


def test_every_rule_is_deterministic_and_changes_the_text() -> None:
    for kind in mutate.KINDS:
        for note, para in (
            (AIRTEL, AIRTEL_P),
            (SPREADS, SPREADS_P),
            (STOVALL, STOVALL_P),
            (EPS, ""),
            (STIMULUS, STIMULUS_P),
        ):
            a, b = mutate.mutate(kind, note, para), mutate.mutate(kind, note, para)
            assert a == b
            if a is not None:
                assert a.mutated != note and a.kind == kind


# ---------------------------------------------------------------- real notes from the cache

PARA = "The RBI held rates. It said inflation may ease by March."
URL = "https://www.livemint.com/economy/rbi-holds-rates.html"
URLS = frozenset({URL})
SERVED = "restate-v2+verify-v2"
CONCEPTS = {
    "c_repo_rate": {"label": "Repo rate", "definition": "The lending rate.", "domain": "finance"},
    "c_inflation": {"label": "Inflation", "definition": "Rising prices.", "domain": "economics"},
    "c_vaccine": {"label": "Vaccine", "definition": "A jab.", "domain": "health"},
}


def _content(source: str = "fetch", url: str = URL) -> dict:
    return {
        "content_id": "doc1",
        "url": url,
        "final_url": url,
        "site": "Mint",
        "source": source,
        "paragraphs": [{"id": "p1", "text": PARA}],
        "demands": [
            {"id": "d1", "paragraph_id": "p1", "target_id": "c_inflation", "salience": 0.9,
             "anchor": {"exact": "inflation", "prefix": "It said ", "suffix": " may"}},
            {"id": "d2", "paragraph_id": "p1", "target_id": "c_repo_rate", "salience": 0.4,
             "anchor": {"exact": "rates", "prefix": "held ", "suffix": "."}},
        ],
    }  # fmt: skip


def _entry(span_source: str, mode: str = "span", **kw: object) -> dict:
    return {
        "part": "restatement",
        "verified": True,
        "mode": mode,
        "content_id": "doc1",
        "paragraph_id": "p1",
        "span_hash": sha1(f"doc1|p1|{span_source}"),
        "concept_id": "c_inflation" if mode == "span" else None,
        "prompt_version": SERVED,
        "models": {"generate": "vertex_ai/gemini-3.8-flash"},
        "author_says": "The RBI said inflation may ease by March.",
    } | kw


def test_match_rebuilds_a_span_notes_inputs() -> None:
    note = sources.match("R001", _entry("inflation"), _content(), CONCEPTS, SERVED)
    assert note is not None
    assert (note.span, note.sentence, note.domain) == (
        "inflation",
        "It said inflation may ease by March.",
        "economics",
    )
    assert note.paragraph == PARA and note.concept_label == "Inflation"
    assert note.group == "business" and note.release == "served"


def test_match_rebuilds_a_paragraph_note_with_its_most_salient_concept() -> None:
    entry = _entry(f"para|{PARA}", mode="paragraph")
    note = sources.match("R002", entry, _content(), CONCEPTS, SERVED)
    assert note is not None
    assert note.span == PARA and note.concept_id == "c_inflation"


def test_match_drops_a_note_whose_span_is_gone() -> None:
    assert sources.match("R003", _entry("deflation"), _content(), CONCEPTS, SERVED) is None


def test_old_prompt_versions_and_whole_cards_are_legacy() -> None:
    old = _entry("inflation", prompt_version="restate-v1+verify-v2")
    whole = _entry("inflation", part=None, prompt_version="explain-v3+verify-v1")
    assert sources.match("R004", old, _content(), CONCEPTS, SERVED).release == "legacy"
    assert sources.match("R005", whole, _content(), CONCEPTS, SERVED).release == "legacy"
    assert sources.is_note(whole)


def test_collect_keeps_only_corpus_articles_and_english_notes() -> None:
    entries = [
        ("k1", _entry("inflation")),
        ("k2", _entry("rates", concept_id="c_repo_rate")),
        ("k3", _entry("inflation", part="translation")),  # w2-languages: never sampled
        ("k4", _entry("inflation", part="background", author_says=None)),
        ("k5", _entry("inflation", verified=False)),
        ("k6", _entry("inflation", content_id="doc2")),  # brought in by a reader
        ("k7", _entry("inflation", content_id="doc3")),  # not on staging
        ("k8", _entry("inflation", content_id="doc4")),  # fetch, but a URL a reader pasted
        ("k9", _entry("deflation")),  # span no longer in the article
    ]
    contents = {
        "doc1": _content(),
        "doc2": _content("user_ingested"),
        "doc3": None,
        "doc4": _content(url="https://example.com/pasted"),
    }
    got = sources.collect(entries, contents, CONCEPTS, URLS, SERVED)
    assert [n.id for n in got.notes] == ["R001", "R002"]
    assert [n.span for n in got.notes] == ["inflation", "rates"]
    assert (got.skipped_private, got.skipped_unmatched) == (3, 1)


def test_domain_groups_keep_unknown_apart() -> None:
    assert sources.domain_group("finance") == "business"
    assert sources.domain_group("health") == "non-business"
    assert sources.domain_group(None) == "unknown"


def test_corpus_urls_reads_both_committed_lists(tmp_path) -> None:
    (tmp_path / "corpus_urls.txt").write_text("# header\nhttps://a.example/1\tmint\n")
    (tmp_path / "heldout_urls.txt").write_text("https://b.example/2\tbbc\n\n")
    assert sources.corpus_urls(tmp_path) == {"https://a.example/1", "https://b.example/2"}


def test_dropped_attribution_absorbs_the_speakers_job_title() -> None:
    note = (
        "According to Seema Srivastava, Senior Research Analyst at SMC Global Securities, food "
        "price spikes threaten second-round effects."
    )
    m = mutate.dropped_attribution(note, "Food price spikes threaten effects, she said.")
    assert m is not None and m.mutated == "Food price spikes threaten second-round effects."


def test_dropped_attribution_refuses_official_releases_and_dangling_cuts() -> None:
    src = "The extension will cover exports, the Department of Commerce said in a release."
    note = "The Department of Commerce stated in a release that the extension covers exports."
    assert mutate.dropped_attribution(note, src) is None
    note = "According to the release, the existing rates will continue unchanged."
    assert mutate.dropped_attribution(note, src) is None
    note = "SBI Research stated in its report that the balance of risks has tilted."
    assert mutate.dropped_attribution(note, "The risks have tilted, SBI Research said.") is None


def test_dropped_attribution_refuses_a_whole_clause_as_speaker() -> None:
    note = (
        "The justice department's investigation would end up stalling Kevin Warsh's confirmation "
        "as Fed chair, after a key Republican senator said he would hold out."
    )
    assert mutate.dropped_attribution(note, "A senator said he would hold out.") is None


# ---------------------------------------------------------------- freeze (selection rules)


def _cand(dom: str, cid: str, n: int) -> dict:
    return {"key": f"{dom}{cid}{n}", "domain": dom, "content_id": cid, "span": f"s{n}"}


def test_pick_spans_round_robins_domains_with_caps_and_reserves() -> None:
    cands = [_cand("law", "a", 1), _cand("law", "a", 2), _cand("law", "b", 3),
             _cand("health", "c", 4), _cand("health", "d", 5), _cand("sports", "e", 6)]  # fmt: skip
    got = freeze.pick_spans(cands, ["law", "health", "sports"], want=3, reserve=1, cap=2)
    assert [s["span"] for s in got] == ["s4", "s1", "s6", "s5"]  # health, law, sports, health
    assert [s["reserve"] for s in got] == [False, False, False, True]
    assert all("key" not in s for s in got)


def test_pick_spans_can_take_every_span_of_an_article() -> None:
    cands = [_cand("law", "a", 1), _cand("law", "a", 2)]
    got = freeze.pick_spans(cands, ["law"], want=2, reserve=0, cap=None, one_per_article=False)
    assert [s["span"] for s in got] == ["s1", "s2"]


def _adv(kind: str, base: str, para: str) -> dict:
    return {"id": f"{base}-{kind}", "perturbation": kind, "base": base, "paragraph": para}


def test_select_adversarial_caps_bases_and_paragraphs_and_never_fills_with_numbers() -> None:
    cands = {k: [] for k in mutate.KINDS}
    cands["changed_number"] = [_adv("changed_number", f"B{i}", f"p{i}") for i in range(40)]
    # Round-robin in KINDS order: B0 gets a number, then a hedge; its negation is its third type.
    cands["dropped_hedge"] = [_adv("dropped_hedge", "B0", "p0x")]
    cands["flipped_negation"] = [
        _adv("flipped_negation", "B0", "p0"),  # skipped: B0 already has two types
        _adv("flipped_negation", "B1", "same"),
        _adv("flipped_negation", "B2", "same"),  # skipped: same paragraph as B1's, same type
    ]
    got = freeze.select_adversarial(cands)
    kinds = Counter(c["perturbation"] for c in got)
    assert kinds["changed_number"] == freeze.PER_TYPE  # never used to fill the gap
    negations = [c["id"] for c in got if c["perturbation"] == "flipped_negation"]
    assert negations == ["B1-flipped_negation"]
    assert any(c["id"] == "B0-dropped_hedge" for c in got)


def test_hallucination_order_round_robins_strata_and_covers_everyone() -> None:
    notes = [{"id": f"R{i}", "group": "business", "origin": "cache"} for i in range(4)] + [
        {"id": f"F{i}", "group": "non-business", "origin": "fresh"} for i in range(2)
    ]
    order = freeze.hallucination_order(notes)
    assert sorted(order) == sorted(n["id"] for n in notes)
    assert {order[0][0], order[1][0]} == {"R", "F"}  # first two come from the two strata


def test_open_notes_are_labelled_hand_written_non_business() -> None:
    case = {
        "id": "O01", "mode": "span", "domain": "health", "source": {"site": "BBC News"},
        "span": "ADHD", "paragraph": "Experts said ADHD labels harm people.",
        "concept": {"id": "c_adhd", "label": "ADHD", "definition": "A condition."},
        "card": {"author_says": "Experts said ADHD labels harm people's prospects."},
    }  # fmt: skip
    (note,) = freeze.open_notes([case])
    assert (note["origin"], note["writer"], note["group"]) == (
        "frozen_open",
        "hand-written",
        "non-business",
    )


# ---------------------------------------------------------------- report.py (Wave 2 fix)


def test_report_skips_result_files_from_other_suites(tmp_path, monkeypatch) -> None:
    from evals import report

    (tmp_path / "resolve-effort-x.json").write_text('{"tasks": {}}')  # no meta, no summary
    (tmp_path / "list.json").write_text("[]")
    monkeypatch.setattr(report, "RESULTS", tmp_path)
    assert report.runs() == []


def test_a_style_variant_is_an_experiment_never_the_landing_row() -> None:
    from evals import report

    served = {"restate": "low", "explain": "low", "verify": None, "verify_background": None}

    def run(**meta: object) -> dict:
        return {"meta": {"reasoning_effort": served, "frame": None} | meta}

    assert report.experimental(run(style="simpler"))
    assert not report.experimental(run())  # runs saved before styles existed
    assert not report.experimental(run(style="normal"))
    assert not report.experimental(run(style=None))


# ---------------------------------------------------------------- summary (reporting rules)


def _row(i: str, checks=False, judge=False, grounding=False, status="passed", **kw) -> dict:
    return {"id": i, "caught_by_checks": checks, "caught_by_judge": judge,
            "caught_by_grounding": grounding, "grounding_status": status} | kw  # fmt: skip


def test_errors_and_unavailable_grounding_are_not_verdicts() -> None:
    rows = [
        _row("a", judge=True),
        _row("b", grounding=True, status="failed"),
        _row("c", status="unavailable"),  # judge and checks passed it; grounding unknown
        _row("d", error="LLMTimeout"),
    ]
    model = summary.cell(rows, summary.caught_model)
    assert (model.k, model.n, model.excluded) == (2, 2, 2)  # c: no judge catch, grounding unknown
    after = summary.cell(rows, summary.caught_after)
    assert (after.k, after.n, after.excluded) == (2, 2, 2)
    before = summary.cell(rows, summary.caught_before)
    assert (before.k, before.n, before.excluded) == (1, 3, 1)


def test_a_judge_catch_counts_even_when_grounding_is_unavailable() -> None:
    row = _row("x", judge=True, status="unavailable")
    assert summary.caught_model(row) is True and summary.caught_after(row) is True
    assert summary.caught_layer("grounding")(row) is None


def test_only_grounding_is_the_paired_difference() -> None:
    rows = [_row("a", grounding=True, status="failed"),  # only grounding
            _row("b", judge=True, grounding=True, status="failed"),  # judge too: not counted
            _row("c"), _row("d", status="unavailable")]  # fmt: skip
    c = summary.cell(rows, summary.only_grounding)
    assert (c.k, c.n, c.excluded) == (1, 3, 1)


def test_accepted_is_the_complement_of_caught() -> None:
    assert summary.accepted_before(_row("a")) is True
    assert summary.accepted_after(_row("a", grounding=True, status="failed")) is False
    assert summary.accepted_after(_row("a", status="unavailable")) is None


def test_agreement_skips_notes_without_both_verdicts() -> None:
    notes = [{"id": i} for i in "abcd"]
    ours = {"a": _row("a"), "b": _row("b", judge=True), "c": _row("c"), "d": _row("d", error="x")}
    google = {"a": {"grounded": True}, "b": {"grounded": False}, "c": {"grounded": False}}
    table, missing = summary.agreement(notes, ours, google, summary.accepted_before)
    assert (table.both_yes, table.ours_only, table.theirs_only, table.both_no) == (1, 1, 0, 1)
    assert missing == 1


# ---------------------------------------------------------------- google_eval (pure parts)

NOTE = {"id": "F001", "mode": "span", "span": "repo rate", "note": "The RBI held the repo rate.",
        "paragraph": "The RBI held the repo rate at 5.5% on Friday."}  # fmt: skip


def test_case_spec_sends_the_note_and_paragraph_only() -> None:
    g = google_eval.case_spec(NOTE, "grounding")
    assert g == {
        "eval_case_id": "F001",
        "prompt": "Restate what the author says in this paragraph about 'repo rate'.",
        "response": "The RBI held the repo rate.",
        "context": NOTE["paragraph"],
    }
    h = google_eval.case_spec(NOTE, "hallucination")
    assert h["tool_response"]["response"] == {"paragraph": NOTE["paragraph"]}
    assert "context" not in h


def test_parse_result_reads_score_and_sentence_labels() -> None:
    labels = '[{"sentence": "S.", "label": "supported", "rationale": "r", "excerpt": "e"}]'
    r = google_eval.parse_result("F001", "grounding", {"score": 1.0, "explanation": labels})
    assert r["grounded"] is True and r["sentences"][0]["label"] == "supported"
    zero = google_eval.parse_result("F001", "grounding", {"score": 0.0})
    assert zero["grounded"] is False


def test_parse_result_marks_errors_and_missing_scores() -> None:
    assert "error" in google_eval.parse_result("F001", "grounding", None)
    assert "error" in google_eval.parse_result("F001", "grounding", {"error_message": "quota"})
    assert "error" in google_eval.parse_result("F001", "grounding", {"score": None})


def test_parse_explanation_flattens_the_agent_shape_and_tolerates_junk() -> None:
    agent = (
        '[{"response": "x", "score": 1, "explanation": [{"sentence": "S.", "label": "no_rad"}]}]'
    )
    assert google_eval.parse_explanation(agent) == [{"sentence": "S.", "label": "no_rad"}]
    assert google_eval.parse_explanation("not json") == []
    assert google_eval.parse_explanation(None) == []


def test_negative_control_sends_the_mutated_note_against_its_source() -> None:
    case = {"id": "R070-num", "mode": "span", "span": "repo rate", "perturbation": "changed_number",
            "original": "Rates rose 25 bps.", "author_says": "Rates rose 20 bps.",
            "paragraph": "Rates rose 25 bps on Friday."}  # fmt: skip
    note = google_eval.adversarial_note(case)
    spec = google_eval.case_spec(note, "grounding")
    assert spec["response"] == "Rates rose 20 bps." and spec["context"] == case["paragraph"]
    assert spec["eval_case_id"] == "R070-num"


def test_negative_control_table_pairs_google_with_our_verifier_per_case() -> None:
    cases = [{"id": "a", "perturbation": "dropped_attribution"},
             {"id": "b", "perturbation": "dropped_attribution"},
             {"id": "c", "perturbation": "flipped_negation"}]  # fmt: skip
    rows = [_row("a", judge=True), _row("b"), _row("c", judge=True)]
    google = {"a": {"grounded": True}, "b": {"grounded": False}, "c": {"error": "429"}}
    table = summary.negative_control_lines(cases, rows, google)
    attr = next(x for x in table if x.startswith("| dropped_attribution"))
    # a: only we caught; b: only Google caught
    assert "| 1/2 (50%" in attr and attr.endswith("| 1 | 1 | 0 |")
    every = next(x for x in table if x.startswith("| all"))
    assert "[1 without a verdict]" in every  # c's 429 is not a Google verdict
    assert summary.google_caught(None) is None and summary.google_caught({"grounded": False})


def test_merge_retry_replaces_only_errored_rows_and_keeps_order() -> None:
    previous = [
        {"id": "A", "metric": "hallucination", "grounded": True, "score": 1.0},
        {"id": "B", "metric": "hallucination", "error": "429"},
        {"id": "C", "metric": "hallucination", "error": "429"},
    ]
    redo = [
        {"id": "B", "metric": "hallucination", "grounded": False, "score": 0.0},
        {"id": "C", "metric": "hallucination", "error": "429"},
        {"id": "A", "metric": "hallucination", "grounded": False, "score": 0.0},  # never redone
    ]
    merged = google_eval.merge_retry(previous, redo)
    assert [r["id"] for r in merged] == ["A", "B", "C"]
    assert merged[0]["grounded"] is True  # an existing verdict is kept
    assert merged[1]["grounded"] is False and "error" in merged[2]


def test_pct_never_rounds_a_miss_up_to_100_or_a_hit_down_to_0() -> None:
    assert stats.pct(199, 200) == "99.5%"
    assert stats.pct(1, 300) == "0.3%"
    assert stats.pct(24, 25) == "96%" and stats.pct(25, 25) == "100%" and stats.pct(0, 5) == "0%"
    assert stats.rate(199, 200).startswith("199/200 (99.5%;")


def test_self_cited_counts_evidence_found_only_in_the_note() -> None:
    notes = [{"id": "X", "paragraph": "Rates rose 5%.", "note": "The author lists rates."}]
    rows = {
        "X": {
            "sentences": [
                {"label": "supported", "supporting_excerpt": "The author lists rates."},  # note
                {"label": "supported", "supporting_excerpt": "Rates rose 5%."},  # source
                {"label": "supported", "excerpt": "'rates rose 5%.'"},  # quoted, case
                {"label": "no_rad"},  # no excerpt: not counted
            ]
        },
        "unknown": {"sentences": [{"supporting_excerpt": "x"}]},
    }
    assert summary.self_cited(rows, notes) == (1, 3, ["X"])


def test_fresh_comparison_reports_writers_and_a_primary_writer_only_cut() -> None:
    def note(i: str, group: str, writer: str) -> dict:
        return {"id": i, "origin": "fresh", "group": group, "writer": f"vertex_ai/{writer}"}

    notes = [note("a", "non-business", "gemini-4-hydrogen"),
             note("b", "non-business", "gemini-3.5-flash-lite"),
             note("c", "business", "gemini-4-hydrogen")]  # fmt: skip
    ours = {i: _row(i) for i in "abc"}
    google = {i: {"grounded": True} for i in "abc"}
    out = summary.fresh_comparison(notes, ours, google)
    nb = out["non-business"]
    assert nb["writers"] == {"gemini-4-hydrogen": 1, "gemini-3.5-flash-lite": 1}
    assert nb["primary_after"][0].n == 1 and out["business"]["primary_after"][0].n == 1


def test_usage_lines_swap_the_charged_google_estimate_for_the_measured_cost() -> None:
    spend = [
        {"run": "verify-real", "actual_usd": 0.50},
        {"run": "google-full-grounding", "actual_usd": 1.24},
    ]
    usage = {
        "prices_usd_per_million": {"input": 0.30, "output": 2.50},
        "windows": [{"run": "google-full-grounding", "input": 1_000_000, "output": 100_000}],
        "whole_day": {"input": 1_000_000, "output": 100_000},
    }
    (line,) = [x for x in summary.usage_lines(spend, usage) if x]
    assert "whole day $0.55 against $1.24 charged" in line
    assert "Measured stream total **$1.05**" in line  # 0.50 + 0.55
    assert summary.usage_lines(spend, None) == []
