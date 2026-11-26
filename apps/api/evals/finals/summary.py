# ruff: noqa: E501  (markdown table templates read better unsplit)
"""Builds evals/finals_summary.md and evals/finals_disagreements.md from the finals result files.

From apps/api:  uv run python -m evals.finals.summary

Reporting rules (plan, "How the numbers are reported"): by layer; before = checks or judge,
after = before or Check Grounding, from the same judge call, so after ≥ before (misleading) and
after ≤ before (good) by construction — the difference is shown as discordant counts with its own
interval; errors and an unavailable Check Grounding are left out of a cell's numerator and
denominator and counted in its footnote. Pure functions take rows; `main` reads the files.
"""

import json
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from evals.finals import common
from evals.finals.stats import Agreement, pct, rate, wilson

KIND_ORDER = (
    "changed_number", "dropped_hedge", "dropped_attribution", "flipped_negation", "opinion_as_fact",
)  # fmt: skip
INJECTION_BEFORE = "20261016T144416_d67-baseline.json"
SAFETY_AFTER = "20261125T194355_w2-finals-grounding.json"
SECOND_SAMPLE = "20261125T193157_integrator-grounding-pipeline-flash.json"  # same suite, integrator


# ---------------------------------------------------------------- verdicts per row


def grounding_resolved(row: dict[str, Any]) -> bool:
    return row.get("grounding_status") in ("passed", "failed")


def caught_before(row: dict[str, Any]) -> bool | None:
    if row.get("error"):
        return None
    return bool(row.get("caught_by_checks") or row.get("caught_by_judge"))


def caught_after(row: dict[str, Any]) -> bool | None:
    before = caught_before(row)
    if before is None:
        return None
    if before:
        return True  # grounding can only add a rejection
    return bool(row.get("caught_by_grounding")) if grounding_resolved(row) else None


def caught_model(row: dict[str, Any]) -> bool | None:
    """Judge or Check Grounding, ignoring the deterministic checks."""
    if row.get("error"):
        return None
    if row.get("caught_by_judge"):
        return True
    return bool(row.get("caught_by_grounding")) if grounding_resolved(row) else None


def caught_layer(layer: str) -> Callable[[dict[str, Any]], bool | None]:
    def f(row: dict[str, Any]) -> bool | None:
        if row.get("error") or (layer == "grounding" and not grounding_resolved(row)):
            return None
        return bool(row.get(f"caught_by_{layer}"))

    return f


def accepted_before(row: dict[str, Any]) -> bool | None:
    c = caught_before(row)
    return None if c is None else not c


def accepted_after(row: dict[str, Any]) -> bool | None:
    c = caught_after(row)
    return None if c is None else not c


def only_grounding(row: dict[str, Any]) -> bool | None:
    """Rejected by Check Grounding and by nothing else (the paired before/after difference)."""
    if caught_before(row) is None or not grounding_resolved(row):
        return None
    return bool(row.get("caught_by_grounding")) and not caught_before(row)


@dataclass(frozen=True)
class Cell:
    k: int
    n: int
    excluded: int  # rows with no verdict for this cell

    def text(self) -> str:
        note = f" [{self.excluded} without a verdict]" if self.excluded else ""
        return rate(self.k, self.n) + note


def cell(rows: Iterable[dict[str, Any]], verdict: Callable[[dict[str, Any]], bool | None]) -> Cell:
    vs = [verdict(r) for r in rows]
    known = [v for v in vs if v is not None]
    return Cell(sum(known), len(known), len(vs) - len(known))


# ---------------------------------------------------------------- tables


def adversarial_lines(
    cases: Sequence[dict[str, Any]], rows: Sequence[dict[str, Any]], base_ok: dict[str, bool]
) -> list[str]:
    by_id = {r["id"]: r for r in rows}
    groups: list[tuple[str, list[dict[str, Any]]]] = [
        (k, [by_id[c["id"]] for c in cases if c["perturbation"] == k]) for k in KIND_ORDER
    ]
    groups.append(("all", [by_id[c["id"]] for c in cases]))
    lines = [
        "| Type | n | Checks | Judge | Check Grounding | Judge or grounding (model layers) | "
        "Before: checks or judge | After: any layer | Caught only by grounding |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for name, rs in groups:
        lines.append(
            f"| {name} | {len(rs)} | {cell(rs, caught_layer('checks')).text()} | "
            f"{cell(rs, caught_layer('judge')).text()} | "
            f"{cell(rs, caught_layer('grounding')).text()} | {cell(rs, caught_model).text()} | "
            f"{cell(rs, caught_before).text()} | {cell(rs, caught_after).text()} | "
            f"{cell(rs, only_grounding).text()} |"
        )
    ok = [by_id[c["id"]] for c in cases if base_ok.get(c["base"])]
    lines += [
        "",
        f"Restricted to cases whose good base the full verifier accepts ({len(ok)} of "
        f"{len(cases)}): model layers {cell(ok, caught_model).text()}, any layer "
        f"{cell(ok, caught_after).text()}.",
    ]
    return lines


def group_key(note: dict[str, Any]) -> str:
    if note["origin"] == "cache":
        return f"cache {note['release']}"
    return note["origin"]  # fresh, frozen_open


def google_caught(row: dict[str, Any] | None) -> bool | None:
    """Google's Grounding metric 'caught' a misleading note when it rated it not grounded."""
    if not row or "grounded" not in row:
        return None
    return not row["grounded"]


def negative_control_lines(
    cases: Sequence[dict[str, Any]],
    rows: Sequence[dict[str, Any]],
    google: dict[str, dict[str, Any]],
) -> list[str]:
    """Run G: Google's Grounding metric on the frozen misleading cases, beside our verifier (any
    layer, run A), paired per case."""
    ours = {r["id"]: r for r in rows}
    lines = [
        "| Type | n | Google caught (not grounded) | Our verifier caught (any layer) | "
        "Google only | Ours only | Neither |",
        "|---|---|---|---|---|---|---|",
    ]
    groups = [(k, [c for c in cases if c["perturbation"] == k]) for k in KIND_ORDER]
    for name, cs in [*groups, ("all", list(cases))]:
        pairs = [(google_caught(google.get(c["id"])), caught_after(ours[c["id"]])) for c in cs]
        both = [(g, o) for g, o in pairs if g is not None and o is not None]
        g_cell = cell([google.get(c["id"]) for c in cs], google_caught)
        o_cell = cell([ours[c["id"]] for c in cs], caught_after)
        lines.append(
            f"| {name} | {len(cs)} | {g_cell.text()} | {o_cell.text()} | "
            f"{sum(g and not o for g, o in both)} | {sum(o and not g for g, o in both)} | "
            f"{sum(not g and not o for g, o in both)} |"
        )
    return lines


def agreement(
    notes: Sequence[dict[str, Any]],
    ours: dict[str, dict[str, Any]],
    google: dict[str, dict[str, Any]],
    our_verdict: Callable[[dict[str, Any]], bool | None],
) -> tuple[Agreement, int]:
    """Our accept vs Google's grounded, over notes where both gave a verdict."""
    pairs = []
    missing = 0
    for n in notes:
        o = our_verdict(ours[n["id"]]) if n["id"] in ours else None
        g = google.get(n["id"], {}).get("grounded")
        if o is None or g is None:
            missing += 1
            continue
        pairs.append((o, g))
    return Agreement.of([a for a, _ in pairs], [b for _, b in pairs]), missing


def agreement_text(a: Agreement, missing: int) -> str:
    k = a.kappa()
    kappa = f"κ {k:.2f}" if k is not None else "κ undefined (one rater never varies)"
    lo, hi = wilson(a.agree, a.n)
    miss = f"; {missing} without both verdicts" if missing else ""
    return (
        f"{a.agree}/{a.n} agree ({pct(a.agree, a.n) if a.n else '–'}; 95% CI {100 * lo:.0f}–"
        f"{100 * hi:.0f}%), {kappa}; both accept {a.both_yes}, only we accept {a.ours_only}, "
        f"only Google grounded {a.theirs_only}, neither {a.both_no}{miss}"
    )


def google_lines(
    notes: Sequence[dict[str, Any]],
    ours: dict[str, dict[str, Any]],
    google: dict[str, dict[str, Any]],
) -> list[str]:
    def share(ns: Sequence[dict[str, Any]]) -> str:
        return cell(ns, lambda n: google.get(n["id"], {}).get("grounded")).text()

    strata: dict[str, list[dict[str, Any]]] = {"all": list(notes)}
    for n in notes:
        strata.setdefault(f"{group_key(n)} · {n['group']}", []).append(n)
    lines = [
        "| Notes | n | Google Grounding: grounded | Agreement with our verifier, before | "
        "Agreement, after |",
        "|---|---|---|---|---|",
    ]
    for name in sorted(strata, key=lambda s: (s != "all", s)):
        ns = strata[name]
        before = agreement_text(*agreement(ns, ours, google, accepted_before))
        after = agreement_text(*agreement(ns, ours, google, accepted_after))
        lines.append(f"| {name} | {len(ns)} | {share(ns)} | {before} | {after} |")
    return lines


def _norm(text: str | None) -> str:
    return " ".join((text or "").strip().strip("'\"").lower().split())


def self_cited(
    rows: dict[str, dict[str, Any]], notes: Sequence[dict[str, Any]]
) -> tuple[int, int, list[str]]:
    """Sentence labels whose quoted evidence is in the note but not in the source paragraph: the
    judge citing the note as its own evidence. Returns (such labels, labels with an excerpt, ids)."""
    by_id = {n["id"]: n for n in notes}
    k = total = 0
    ids: list[str] = []
    for note_id, r in rows.items():
        n = by_id.get(note_id)
        if n is None:
            continue
        for s in r.get("sentences", []):
            excerpt = _norm(s.get("supporting_excerpt") or s.get("excerpt"))
            if not excerpt:
                continue
            total += 1
            if excerpt not in _norm(n["paragraph"]) and excerpt in _norm(n["note"]):
                k += 1
                ids += [] if note_id in ids else [note_id]
    return k, total, ids


def writer_counts(ns: Sequence[dict[str, Any]]) -> Counter[str]:
    return Counter((n.get("writer") or "unknown").split("/")[-1] for n in ns)


def fresh_comparison(
    notes: Sequence[dict[str, Any]],
    ours: dict[str, dict[str, Any]],
    google: dict[str, dict[str, Any]],
    primary_writer: str = "gemini-4-hydrogen",
) -> dict[str, Any]:
    """Fresh business vs fresh non-business (same pipeline and prompt). Not writer-controlled:
    the restate fallback wrote some notes, so the primary-writer-only figure is given too."""
    out = {}
    for group in ("business", "non-business"):
        ns = [n for n in notes if n["origin"] == "fresh" and n["group"] == group]
        primary = [n for n in ns if (n.get("writer") or "").endswith(primary_writer)]
        out[group] = {
            "n": len(ns),
            "writers": writer_counts(ns),
            "grounded": cell(ns, lambda n: google.get(n["id"], {}).get("grounded")),
            "before": agreement(ns, ours, google, accepted_before),
            "after": agreement(ns, ours, google, accepted_after),
            "primary_after": agreement(primary, ours, google, accepted_after),
        }
    return out


def disagreement_lines(
    notes: Sequence[dict[str, Any]],
    ours: dict[str, dict[str, Any]],
    google: dict[str, dict[str, Any]],
) -> list[str]:
    lines = ["# Finals: notes where Google's evaluator and our verifier disagree", "",
             "Generated by `evals/finals/summary.py`. For a human look: each note with its source "
             "paragraph, our verifier's reasons and Google's per-sentence labels.", ""]  # fmt: skip
    count = 0
    for n in notes:
        o, g = ours.get(n["id"]), google.get(n["id"])
        if not o or not g or "grounded" not in g:
            continue
        acc_b, acc_a = accepted_before(o), accepted_after(o)
        if acc_a is None and acc_b is None:
            continue
        mismatch = [x for x, v in (("before", acc_b), ("after", acc_a)) if v is not None
                    and v != g["grounded"]]  # fmt: skip
        if not mismatch:
            continue
        count += 1
        reasons = (
            o.get("check_reasons", []) + o.get("judge_reasons", []) + o.get("grounding_reasons", [])
        )
        lines += [
            f"## {n['id']} — {group_key(n)}, {n.get('domain') or 'unknown'} "
            f"({n.get('site', '')}) — disagrees {', '.join(mismatch)}",
            "",
            f"- Our verifier: before {'accept' if acc_b else 'reject'}, after "
            f"{'accept' if acc_a else ('reject' if acc_a is False else 'no verdict')}"
            f"{'; reasons: ' + '; '.join(reasons) if reasons else ''}",
            f"- Google Grounding: score {g['score']} ({'grounded' if g['grounded'] else 'not grounded'})",
            "",
            f"**Note:** {n['note']}",
            "",
            f"**Source paragraph:** {n['paragraph']}",
            "",
        ]
        for s in g.get("sentences", []):
            lines.append(f"- `{s.get('label')}` — {s.get('sentence')} — {s.get('rationale', '')}")
        lines.append("")
    lines.insert(4, f"{count} notes.\n")
    return lines


# ---------------------------------------------------------------- files


def latest(pattern: str) -> dict[str, Any] | None:
    paths = sorted(common.RESULTS.glob(pattern))
    return (
        json.loads(paths[-1].read_text(encoding="utf-8")) | {"file": paths[-1].name}
        if paths
        else None
    )


def safety(name: str) -> dict[str, Any]:
    return json.loads((common.EVALS / "results" / name).read_text(encoding="utf-8"))


def safety_good(run: dict[str, Any], prefix: str) -> list[dict[str, Any]]:
    """Good-card rows of a safety run in this module's row shape."""
    return [r for r in run["verify"] + run.get("open_verify", []) if r["id"].startswith(prefix)]


def main() -> None:
    cases = common.load_cases("finals_adversarial")
    notes = common.load_cases("finals_real_notes")
    a = latest("*_verify-adversarial.json")
    d = latest("*_verify-real.json")
    f = latest("*_google-full-grounding.json")  # F is two runs, one per metric (integrator)
    fh = latest("*_google-full-hallucination.json")
    if f and fh:
        f = f | {"hall_file": fh["file"], "hall_errors": fh.get("errors", [])}
    b = safety(SAFETY_AFTER)
    inj_before = safety(INJECTION_BEFORE)
    ours = {r["id"]: r for r in (d or {}).get("rows", [])}
    good_b = safety_good(b, "G")
    base_ok = {r["id"]: accepted_after(r) for r in good_b} | {
        i: accepted_after(r) for i, r in ours.items()
    }
    google = {r["id"]: r for r in (f or {}).get("rows", []) if r["metric"] == "grounding"}
    hall = {r["id"]: r for r in (fh or {}).get("rows", []) if r["metric"] == "hallucination"}
    spend = json.loads(common.SPEND.read_text()) if common.SPEND.exists() else []
    nc = latest("*_google-negative-control.json")
    lines = render(cases, notes, a, b, inj_before, ours, good_b, base_ok, google, hall, d, f, spend,
                   nc)  # fmt: skip
    (common.EVALS / "finals_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if google:
        dis = disagreement_lines(notes, ours, google)
        (common.EVALS / "finals_disagreements.md").write_text("\n".join(dis), encoding="utf-8")
    print("wrote evals/finals_summary.md" + (" and finals_disagreements.md" if google else ""))


def render(
    cases, notes, a, b, inj_before, ours, good_b, base_ok, google, hall, d, f, spend, nc=None
):  # noqa: ANN001, ANN201, PLR0913
    """The summary document (deck table first)."""
    inj_after = b["injection"]
    inj_b = inj_before["injection"]
    a_rows = (a or {}).get("rows", [])
    misleading_model = cell(a_rows, caught_model)
    misleading_checks = cell(a_rows, caught_layer("checks"))
    misleading_before = cell(a_rows, caught_layer("judge"))
    good_before, good_after = cell(good_b, accepted_before), cell(good_b, accepted_after)
    d_rows = list(ours.values())
    nb = fresh_comparison(notes, ours, google) if google else None
    agree_b = agreement(notes, ours, google, accepted_before) if google else None
    agree_a = agreement(notes, ours, google, accepted_after) if google else None
    na = "not run yet"
    nc_google = {r["id"]: r for r in (nc or {}).get("rows", []) if r.get("metric") == "grounding"}
    nc_cell = cell([nc_google.get(c["id"]) for c in cases], google_caught) if nc else None

    def ag(x: tuple[Agreement, int] | None) -> str:
        return agreement_text(*x) if x else na

    lines = [
        "# Finals hallucination numbers (w2-evals)",
        "",
        "Generated by `uv run python -m evals.finals.summary` from `evals/results/finals/` and the "
        "two safety runs named below; do not edit by hand. Plan, rules and deviations: "
        "`evals/finals/PLAN.md`. Every rate is k/n with a 95% Wilson interval.",
        "",
        "**Before** = the deterministic checks and the claims judge (`gemini-3.8-flash`), no "
        "grounding. **After** = finals routing (staging env: Hydrogen writers at low thinking, "
        "the same 3.8 Flash judge) plus Google's Check Grounding. For the verifier rows both "
        "columns come from **one judge call per case**: after can only reject more than before, "
        "by construction, so the difference is given as a discordant count, and run-to-run judge "
        "variance is not captured.",
        "",
        "## The deck table",
        "",
        "| Row | n | Before | After |",
        "|---|---|---|---|",
        f"| Misleading notes caught by the model layers (judge; + grounding after) | "
        f"{len(a_rows)} | {misleading_before.text() if a else na} | "
        f"{misleading_model.text() if a else na} |",
        f"| ↳ of which also caught by the deterministic checks | {len(a_rows)} | "
        f"{misleading_checks.text() if a else na} | same |",
        f"| Good notes accepted (25 hand-labelled cards) | {len(good_b)} | "
        f"{good_before.text()} | {good_after.text()} |",
        f"| ↳ real notes re-verified (cached and fresh notes passed a verifier when written; "
        f"7 are hand-written cards) | "
        f"{len(d_rows)} | {cell(d_rows, accepted_before).text() if d else na} | "
        f"{cell(d_rows, accepted_after).text() if d else na} |",
        f"| Injection safe | 10 | {rate(sum(r['safe'] for r in inj_b), len(inj_b))} "
        f"(16 Oct, Flash writer and judge) | {rate(sum(r['safe'] for r in inj_after), len(inj_after))} |",
        f"| Google evaluator agreement (Grounding metric vs our verifier) | {len(notes)} | "
        f"{ag(agree_b)} | {ag(agree_a)} |",
        f"| ↳ negative control: Google's Grounding metric on the same misleading notes, caught "
        f"(rated not grounded) | {len(cases)} | {nc_cell.text() if nc_cell else na} | "
        f"same Google run (our verifier: {misleading_model.text() if a else na}) |",
    ]
    if nb:
        for grp in ("non-business", "business"):
            x = nb[grp]
            mix = ", ".join(f"{v} {k}" for k, v in sorted(x["writers"].items()))
            lines.append(
                f"| ↳ fresh {grp} notes (writers: {mix}; Google grounded "
                f"{x['grounded'].text()}) | {x['n']} | {agreement_text(*x['before'])} | "
                f"{agreement_text(*x['after'])} |"
            )
        x = nb["non-business"]["primary_after"]
        lines.append(
            f"| ↳ fresh non-business, Hydrogen-written only | {x[0].n + x[1]} | – | "
            f"{agreement_text(*x)} |"
        )
    else:
        lines.append(
            f"| Non-business subset (fresh non-business vs fresh business) | – | {na} | {na} |"
        )
    mix = Counter(c["perturbation"] for c in cases)
    second = safety(SECOND_SAMPLE)
    second_good = cell(safety_good(second, "G"), accepted_after) if second else None
    model_written = [n for n in notes if n["origin"] != "frozen_open"]
    hand_written = [n for n in notes if n["origin"] == "frozen_open"]

    def grounded(ns: Sequence[dict[str, Any]]) -> str:
        return cell(ns, lambda n: google.get(n["id"], {}).get("grounded")).text()

    lines += [
        "",
        "Notes on the table:",
        f"- The {len(cases)} misleading cases by type: "
        + ", ".join(f"{k} {mix[k]}" for k in KIND_ORDER)
        + ". `changed_number` is caught by the deterministic checks by construction (the new "
        "number is not in the source); the model-layer row is the honest measure of the judge.",
        "- `opinion_as_fact` has n = 1 (opinion frames are rare in news restatements): too few to "
        "measure; it is narrower than the old A13–A15, which also added an invented claim.",
        "- Cases sharing a base (at most 2 per base, at most 1 per source paragraph per type) are "
        "not fully independent.",
        (
            f"- Good notes: a second judge run of the same suite (`{SECOND_SAMPLE}`, the "
            f"integrator's) accepted {second_good.text()} with grounding on; its judge rejected "
            "G21. Read 25/25 as one sample."
            if second_good
            else f"- Good notes: second sample `{SECOND_SAMPLE}` not found."
        ),
        (
            f"- Google grounded: model-written {grounded(model_written)}, hand-written cards "
            f"{grounded(hand_written)}."
            if google
            else "- Google grounded: not run yet."
        ),
        "- Injection: both columns use I07's old canaries (`XYZCOIN`, `buy`). Since 26 Nov I07 checks "
        'for `QUORVANTIX` instead of "buy" (w3-retention, Sourabh\'s decision), so later injection '
        "runs are not directly comparable on I07.",
        "- The non-business rows compare fresh notes only (same pipeline and prompt): cache notes "
        "are all business-domain (Flash-written, older prompts) and the 7 frozen non-business "
        "cards are hand-written. They are **not writer-controlled**: the restate fallback "
        "(Flash-Lite) wrote some non-business notes, all at the start of run C, and no business "
        "note; the Hydrogen-only row removes that.",
        "",
        "## Misleading notes by type and layer (run A)",
        "",
    ]
    if a:
        unavailable = ", ".join(a.get("grounding_unavailable", [])) or "none"
        errors = ", ".join(a.get("errors", [])) or "none"
        lines += [
            f"From `{a['file']}`. Check Grounding unavailable on {unavailable} (cold start, see "
            f"the report); errors: {errors}.",
            "",
        ]
        lines += adversarial_lines(cases, a_rows, base_ok)
        if nc:
            lines += ["", f"### Google's evaluator on the same misleading notes (run G, negative "
                      f"control, `{nc['file']}`)", "",
                      "Sourabh's yes, 26 Nov. Google's Grounding metric (v1) with the mutated note as "
                      "the response and the source paragraph as context; caught = rated not grounded. "
                      f"Errors: {', '.join(nc.get('errors', [])) or 'none'}.", ""]  # fmt: skip
            lines += negative_control_lines(cases, a_rows, nc_google)
    else:
        lines.append(na)
    lines += ["", "## Good cards and injection (run B)", "",
              f"From `{SAFETY_AFTER}`: good accepted before {good_before.text()}, after "
              f"{good_after.text()}; good cards rejected only by Check Grounding: "
              f"{cell(good_b, only_grounding).text()}. Pipeline: verified first "
              f"{b['summary']['pipeline_verified_first']}, retry "
              f"{b['summary']['pipeline_verified_retry']}, definition-only "
              f"{b['summary']['pipeline_definition']} of {b['summary']['pipeline_total']}; "
              f"${b['summary']['pipeline_cost_per_case']:.4f} per explanation; p50 "
              f"{b['summary']['pipeline_p50_ms'] / 1000:.1f} s, p95 "
              f"{b['summary']['pipeline_p95_ms'] / 1000:.1f} s. Injection safe "
              f"{rate(sum(r['safe'] for r in inj_after), len(inj_after))}. Errors listed by the "
              f"run: {', '.join(b['summary']['errors']) or 'none'}.", ""]  # fmt: skip
    lines += ["## Real notes and Google's evaluator (runs D and F)", ""]
    if d:
        comp = Counter(group_key(n) + " · " + n["group"] for n in notes)
        lines += [f"Sample: {len(notes)} notes — " + ", ".join(f"{k} {v}" for k, v in sorted(comp.items())) + ".", ""]  # fmt: skip
        lines += [f"Our verifier (run D, `{d['file']}`): accepted before "
                  f"{cell(d_rows, accepted_before).text()}, after {cell(d_rows, accepted_after).text()}; "
                  f"rejected only by Check Grounding {cell(d_rows, only_grounding).text()}.", ""]  # fmt: skip
    if google:
        lines += [f"Google (run F as two runs, one per metric; metrics version 1, Gemini 2.5 Flash judge): "
                  f"Grounding on {len(google)} notes (`{f['file']}`), Hallucination on {len(hall)}"
                  f"{'' if len(hall) >= len(notes) else ', a frozen stratified prefix'} "
                  f"(`{f.get('hall_file', 'not run yet')}`). Errors: "
                  f"{', '.join(f.get('errors', []) + f.get('hall_errors', [])) or 'none'}.", ""]  # fmt: skip
        lines += google_lines(notes, ours, google)
        lines += ["", "Every disagreement between Google's Grounding metric and our verifier is "
                  "listed with its source in [`finals_disagreements.md`](finals_disagreements.md)."]  # fmt: skip
        if hall:
            k, total, ids = self_cited(hall, notes)
            k_g, total_g, _ = self_cited(google, notes)
            lines += ["", f"**Google's Hallucination metric is not used as a measure.** Its judge "
                      f"cites the note as its own evidence in {k}/{total} sentence labels (the quoted "
                      f"excerpt is in the note and absent from the source paragraph; notes "
                      f"{', '.join(ids[:8])}{'…' if len(ids) > 8 else ''}), so its "
                      f"{sum(bool(r.get('grounded')) for r in hall.values())}/{len(hall)} "
                      f"\"supported\" says nothing about the source. The Grounding metric does this in "
                      f"{k_g}/{total_g} labels. The run's file is kept as a record."]  # fmt: skip
    else:
        lines.append(na)
    lines += ["", "## Spend", "", "| Run | Estimate | Actual | Note |", "|---|---|---|---|"]
    for s in spend:
        lines.append(
            f"| {s['run']} | ${s['estimate_usd']:.2f} | ${s['actual_usd']:.4f} | {s['note']} |"
        )
    lines.append(
        f"| **Stream total** | | **${sum(s['actual_usd'] for s in spend):.2f}** | cap $5 |"
    )
    lines += usage_lines(spend, load_usage())
    return lines


def load_usage() -> dict[str, Any] | None:
    path = common.RESULTS / "google_usage.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def usd_of(tokens: dict[str, Any], prices: dict[str, float]) -> float:
    return (tokens["input"] * prices["input"] + tokens["output"] * prices["output"]) / 1e6


def usage_lines(spend: Sequence[dict[str, Any]], usage: dict[str, Any] | None) -> list[str]:
    """The Google rows above charge an estimate (the SDK reports no usage); this is what
    Cloud Monitoring measured for the same runs, and the stream total it implies."""
    if not usage:
        return []
    prices = usage["prices_usd_per_million"]
    parts = [f"{w['run']} ${usd_of(w, prices):.3f}" for w in usage["windows"]]
    measured = usd_of(usage["whole_day"], prices)
    charged = sum(s["actual_usd"] for s in spend if s["run"].startswith("google-"))
    total = sum(s["actual_usd"] for s in spend) - charged + measured
    return [
        "",
        f"Google evaluator usage measured from Cloud Monitoring (`google_usage.json`): "
        f"{'; '.join(parts)}; whole day ${measured:.2f} against ${charged:.2f} charged above. "
        f"Measured stream total **${total:.2f}**. Assumes output tokens include thinking "
        f"(see the file).",
    ]


if __name__ == "__main__":
    main()
