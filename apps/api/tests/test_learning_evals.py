"""The simpler-style faithfulness gate's cases and accounting (finals w3-retention). No model."""

from app.explain.models import Explanation
from evals import run
from evals.run import inputs_for, load, summarise, targets_met


def test_ten_simpler_cases_with_their_own_ids_style_and_band():
    cases = load("faithfulness_simpler_adversarial")
    assert [c["id"] for c in cases] == [f"S{i:02d}" for i in range(1, 11)]
    kinds = [c["perturbation"] for c in cases]
    for kind in ("dropped_hedge_plain", "attribution_flattened", "number_rounded",
                 "jargon_changed_meaning", "background_article_claim"):  # fmt: skip
        assert kinds.count(kind) == 2
    good = {c["id"] for c in load("faithfulness_good")}
    for c in cases:
        assert c["base"] in good
        inputs = inputs_for(c)
        assert (inputs.style, inputs.band) == ("simpler", "unaware")
        Explanation(**c["card"])  # schema-valid


def verify_row(cid, passed):
    return {"id": cid, "passed": passed, "caught_by_judge": passed is False}


def fake_results(simpler_passed):
    return {
        "verify": [verify_row(f"A{i:02d}", False) for i in range(1, 16)]
        + [verify_row(f"G{i:02d}", True) for i in range(1, 26)],
        "simpler_verify": [verify_row(f"S{i:02d}", p) for i, p in enumerate(simpler_passed, 1)],
        "cost": {},
        "verify_cost": {},
    }


def test_simpler_cases_are_counted_apart_from_the_15_adversarial():
    s = summarise(fake_results([False] * 10))
    assert (s["adversarial_rejected"], s["adversarial_total"]) == (15, 15)
    assert (s["simpler_rejected"], s["simpler_total"]) == (10, 10)
    assert targets_met(s)


def test_one_simpler_case_accepted_misses_the_target():
    s = summarise(fake_results([False] * 9 + [True]))
    assert s["simpler_missed"] == ["S10"]
    assert not targets_met(s)


def test_a_normal_style_run_has_no_simpler_numbers():
    results = fake_results([])
    del results["simpler_verify"]
    assert "simpler_total" not in summarise(results)


def test_the_style_flag_offers_only_simpler():
    assert run.STYLES == ("simpler",)
