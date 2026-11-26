"""The Still fuzzy note style (finals w3-retention): existing keys untouched, own keys, own rules,
same prompts."""

from dataclasses import replace

from app import llm
from app.explain import service
from app.explain.inputs import (
    PROMPT_VAR_KEYS,
    RESTATE_STYLE_RULES,
    RESTATE_VAR_KEYS,
    STYLE_RULES,
    ConceptBrief,
    ExplainInputs,
)

BASE = ExplainInputs(
    mode="span",
    content_id="a1",
    paragraph_id="p1",
    span="repo rate",
    sentence="The repo rate rose.",
    paragraph="The repo rate rose. Banks may follow.",
    concepts=(ConceptBrief("c_repo", "repo rate", "The rate at which...", ()),),
    band="heard of",
    thinks_in="software",
    style="normal",
)
RV, BV = "restate-v2+verify-v3", "explain-v5+verify_background-v1"


def test_existing_normal_style_keys_are_byte_identical_to_before():
    """Computed on finals 3cc2514 before the style was added."""
    assert BASE.restate_key(RV) == "d76799cf9db42f349278c9e76a863a923e2dd9c4"
    assert BASE.background_key(BV) == "270fe77220c0c1a8a06bb9a09aa3d966f62d05ce"


def test_simpler_notes_have_keys_of_their_own():
    simpler = replace(BASE, style="simpler", band="unaware")
    assert simpler.restate_key(RV) != BASE.restate_key(RV)
    assert simpler.background_key(BV) != BASE.background_key(BV)
    assert simpler.background_key(BV) != replace(BASE, band="unaware").background_key(BV)


def test_prompt_versions_are_unchanged():
    assert llm.load_prompt("restate").version == "restate-v2"
    assert llm.load_prompt("explain").version == "explain-v5"
    assert service.restate_version().startswith("restate-v2+")


def test_simpler_rules_reach_both_prompts_through_the_same_variables():
    simpler = replace(BASE, style="simpler", band="unaware")
    rv, pv = simpler.restate_vars(), simpler.prompt_vars()
    assert set(rv) == RESTATE_VAR_KEYS and set(pv) == PROMPT_VAR_KEYS
    assert rv["style"] == pv["style"] == "simpler"
    assert rv["style_rule"] == RESTATE_STYLE_RULES["simpler"]
    assert pv["style_rule"] == STYLE_RULES["simpler"]
    assert pv["band"] == "unaware"


def test_the_simpler_restatement_rule_keeps_the_faithfulness_words():
    rule = RESTATE_STYLE_RULES["simpler"]
    for word in ("hedge", "attribution", "number", "negation"):
        assert word in rule


def test_the_simpler_background_rule_defers_analogies_to_the_readers_frame():
    """explain.md: the Background is the only place for an analogy, and only from the reader's
    frame. The style rule must not ask for an example that fights that."""
    rule = STYLE_RULES["simpler"]
    assert "analogy frame (thinks_in)" in rule
    assert "everyday example" not in rule
