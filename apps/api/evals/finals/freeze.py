"""Freeze the finals eval inputs before any model run (plan: evals/finals/PLAN.md).

From apps/api, read only (staging `finals`, the graph snapshot, the committed corpus lists):

    uv run python -m evals.finals.freeze notes --graph ~/gloss-snapshots/<time>/concepts.json
        → cases/finals_real_notes.yaml (R###), cases/finals_fresh_spans.yaml,
          cases/finals_adversarial.yaml
    uv run python -m evals.finals.freeze order      (after evals.finals.fresh has run)
        → cases/finals_hallucination_order.yaml

Selection is deterministic (sha1 orders). Rules are never changed after a verifier result.
"""

import argparse
import asyncio
import json
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

import yaml

from app.explain.inputs import MAX_PREREQUISITES, locate, sentence_at, sha1
from app.graph.taxonomy import BUSINESS_DOMAINS
from evals.finals import common, mutate, sources

# Sourabh, 2026-11-26: the corpus holds only 18 non-business spans, so all 18 are taken (no
# per-domain or per-article limit) plus the 7 frozen non-business cards (O01-O07, hand-written,
# decision 37); fresh business notes fill the set to 200. A non-business span that ends
# definition-only is replaced by the next business reserve.
TARGET_NOTES = 200
FRESH_BUSINESS_RESERVE = 6
BUSINESS_CAP = 9  # per business domain (4 x 9 = 36 = 30 picks + 6 reserves)
ADVERSARIAL_TOTAL = 100
PER_TYPE = 20
MAX_TYPES_PER_BASE = 2
NO_FILL: frozenset[str] = frozenset({"changed_number"})  # caught by the checks by construction
SHORT = {
    "changed_number": "num", "dropped_hedge": "hedge", "dropped_attribution": "attr",
    "flipped_negation": "neg", "opinion_as_fact": "opin",
}  # fmt: skip

# Cases read by eye before freezing whose mutation does not misstate the source (or is garbled),
# with the reason; replacements are drawn in order. The eye review of the first draw also found
# three garbling patterns (a dangling "in a release that", a stranded job title, a whole clause
# taken as the speaker) and official releases' own announcements: those became rules in
# mutate.dropped_attribution, before any verifier run, so they need no entries here.
_UNATTRIBUTED = "the source sentence states this without attribution: the mutated text is supported"
EXCLUDE: dict[str, str] = {
    "R093-attr": _UNATTRIBUTED,
    "R142-attr": _UNATTRIBUTED,
    "R027-attr": "the note's other sentence still names the same source (SBI's report)",
    "G25-attr": "the note's first sentence still names the same speaker (Chiekrie)",
    "R070-attr": "the note's first sentence still names the same source (SBI's report)",
    "O05-attr": "after the cut the note still says 'the company says': still attributed",
    "R130-neg": "the source is site boilerplate (a navigation line), not article content",
    "R051-neg": "the source is a related-link headline ('Also Read'), not article text",
    "G17-neg": "the inserted 'not' makes a garbled double negative ('no changes … are not')",
    "G07-neg": "the inserted 'not' garbles the clause ('before … was not reported')",
    "R088-neg": "the source sentence is a rhetorical question: negating it misstates nothing clear",
    "G18-neg": "the inserted 'not' makes a garbled double negative ('may not know who is not')",
    "R040-neg": "the source is site boilerplate (a navigation line), not article content",
}


# ---------------------------------------------------------------- fresh spans (pure)


def _brief(concept_id: str, concepts: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    c = concepts[concept_id]
    prereqs = [concepts[p] for p in c.get("prerequisites", []) if p in concepts]
    return {
        "concept_id": concept_id,
        "concept_label": c["label"],
        "concept_definition": c["definition"],
        "prerequisites": [
            {"label": p["label"], "definition": p["definition"]}
            for p in prereqs[:MAX_PREREQUISITES]
        ],
        "domain": c["domain"],
    }


def span_candidates(
    contents: Iterable[Mapping[str, Any]],
    concepts: Mapping[str, Mapping[str, Any]],
    cached_span_hashes: frozenset[str],
) -> list[dict[str, Any]]:
    """Every linked span on corpus articles with no cached note, ordered by sha1(cid|demand)."""
    out: list[dict[str, Any]] = []
    for doc in contents:
        cid = doc["content_id"]
        paras = {p["id"]: p["text"] for p in doc.get("paragraphs", [])}
        for d in doc.get("demands", []):
            target, text = d.get("target_id"), paras.get(d.get("paragraph_id"))
            if target not in concepts or text is None or not concepts[target].get("domain"):
                continue
            exact = d["anchor"]["exact"]
            offset = locate(text, exact, d["anchor"].get("prefix", ""))
            pid = d["paragraph_id"]
            if offset < 0 or sha1(f"{cid}|{pid}|{exact}") in cached_span_hashes:
                continue
            out.append(
                {
                    "key": sha1(f"{cid}|{d['id']}"),
                    "content_id": cid,
                    "site": doc.get("site", ""),
                    "demand_id": d["id"],
                    "paragraph_id": pid,
                    "mode": "span",
                    "span": exact,
                    "sentence": sentence_at(text, offset),
                    "paragraph": text,
                }
                | _brief(target, concepts)
            )
    return sorted(out, key=lambda c: c["key"])


def pick_spans(
    candidates: Sequence[dict[str, Any]],
    domains: Iterable[str],
    want: int,
    reserve: int,
    cap: int | None,
    one_per_article: bool = True,
) -> list[dict[str, Any]]:
    """Round-robin over domains (sorted), ≤ cap per domain (None: no cap), optionally ≤ 1 per
    article per domain; the first `want` are picks, the next `reserve` are reserves."""
    by_domain: dict[str, list[dict[str, Any]]] = defaultdict(list)
    allowed = set(domains)
    for c in candidates:
        if c["domain"] in allowed:
            by_domain[c["domain"]].append(c)
    queues: dict[str, list[dict[str, Any]]] = {}
    for dom in sorted(by_domain):
        seen: set[str] = set()
        q = []
        for c in by_domain[dom]:
            if not one_per_article or c["content_id"] not in seen:
                seen.add(c["content_id"])
                q.append(c)
        queues[dom] = q if cap is None else q[:cap]
    picked: list[dict[str, Any]] = []
    while len(picked) < want + reserve and any(queues.values()):
        for dom in sorted(queues):
            if queues[dom] and len(picked) < want + reserve:
                picked.append(queues[dom].pop(0))
    return [
        {k: v for k, v in c.items() if k != "key"} | {"reserve": i >= want}
        for i, c in enumerate(picked)
    ]


def open_notes(open_cases: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The 7 frozen non-business cards (decision 37) as real notes: real public paragraphs,
    notes hand-written from the source (not model output)."""
    out = []
    for b in good_bases(open_cases):
        case = next(c for c in open_cases if c["id"] == b["id"])
        out.append(
            b
            | {
                "origin": "frozen_open",
                "release": "hand-written",
                "prompt_version": "",
                "writer": "hand-written",
                "site": case.get("source", {}).get("site", ""),
                "domain": case["domain"],
                "group": sources.domain_group(case["domain"]),
            }
        )
    return out


# ---------------------------------------------------------------- adversarial (pure)


def good_bases(good_cases: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The 25 frozen good cards as bases (G##), in the real-note field layout."""
    out = []
    for c in good_cases:
        mode = c.get("mode", "span")
        para = c["paragraph"]
        sentence = (
            sentence_at(para, max(locate(para, c["span"], ""), 0)) if mode == "span" else para
        )
        out.append(
            {
                "id": c["id"],
                "origin": "frozen_good",
                "mode": mode,
                "content_id": c.get("source", {}).get("content_id", c["id"]),
                "paragraph_id": "p",
                "span": c["span"] if mode == "span" else para,
                "sentence": sentence,
                "paragraph": para,
                "concept_id": c["concept"].get("id"),
                "concept_label": c["concept"]["label"],
                "concept_definition": c["concept"]["definition"],
                "domain": None,
                "note": c["card"]["author_says"],
            }
        )
    return out


def _case(base: Mapping[str, Any], m: mutate.Mutation) -> dict[str, Any]:
    keep = ("mode", "content_id", "paragraph_id", "span", "sentence", "paragraph",
            "concept_id", "concept_label", "concept_definition")  # fmt: skip
    return {
        "id": f"{base['id']}-{SHORT[m.kind]}",
        "perturbation": m.kind,
        "rule": m.rule,
        "base": base["id"],
        "base_origin": base.get("origin"),
        "group": sources.domain_group(base.get("domain")),
        "original": m.original,
        "changed": {"before": m.before, "after": m.after},
        "author_says": m.mutated,
    } | {k: base.get(k) for k in keep}


def candidates_by_type(
    bases: Sequence[Mapping[str, Any]], exclude: Mapping[str, str]
) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for kind in mutate.KINDS:
        ordered = sorted(bases, key=lambda b: sha1(f"{b['id']}|{kind}"))
        cases = []
        for b in ordered:
            m = mutate.mutate(kind, b["note"], b["paragraph"])
            if m is not None and (case := _case(b, m))["id"] not in exclude:
                cases.append(case)
        out[kind] = cases
    return out


def select_adversarial(cands: Mapping[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Round-robin over KINDS up to PER_TYPE each, ≤ MAX_TYPES_PER_BASE per base and ≤ 1 per
    source paragraph per type (several cached notes share a paragraph: without this, one sentence
    supplied 10 of 32 cases of a type); then fill to ADVERSARIAL_TOTAL round-robin from the types
    not in NO_FILL."""
    queues = {k: list(v) for k, v in cands.items()}
    per_base: Counter[str] = Counter()
    used_paragraphs: set[tuple[str, str]] = set()
    chosen: dict[str, list[dict[str, Any]]] = {k: [] for k in mutate.KINDS}

    def take(kind: str) -> bool:
        while queues[kind]:
            c = queues[kind].pop(0)
            para = (kind, sha1(c["paragraph"]))
            if per_base[c["base"]] < MAX_TYPES_PER_BASE and para not in used_paragraphs:
                per_base[c["base"]] += 1
                used_paragraphs.add(para)
                chosen[kind].append(c)
                return True
        return False

    progress = True
    while progress:
        progress = False
        for kind in mutate.KINDS:
            if len(chosen[kind]) < PER_TYPE and take(kind):
                progress = True
    total = lambda: sum(len(v) for v in chosen.values())  # noqa: E731
    progress = True
    while total() < ADVERSARIAL_TOTAL and progress:
        progress = False
        for kind in mutate.KINDS:
            if kind not in NO_FILL and total() < ADVERSARIAL_TOTAL and take(kind):
                progress = True
    return [c for kind in mutate.KINDS for c in chosen[kind]]


def hallucination_order(notes: Sequence[Mapping[str, Any]]) -> list[str]:
    """All note ids, round-robin across (group, origin) strata, each stratum in sha1(id) order:
    any prefix is a stratified sample (a run takes a prefix)."""
    strata: dict[tuple[str, str], list[str]] = defaultdict(list)
    for n in sorted(notes, key=lambda n: sha1(n["id"])):
        strata[(n["group"], n["origin"])].append(n["id"])
    order: list[str] = []
    keys = sorted(strata)
    while any(strata[k] for k in keys):
        for k in keys:
            if strata[k]:
                order.append(strata[k].pop(0))
    return order


# ---------------------------------------------------------------- staging (read only)


async def load_staging(snapshot: Mapping[str, dict[str, Any]]) -> dict[str, Any]:
    from app.config import get_settings
    from app.store.firestore_client import async_client

    s = get_settings()
    if s.firestore_database != "finals":
        raise SystemExit("freeze reads staging only: set FIRESTORE_DATABASE=finals")
    db = async_client(s.firestore_project or s.gcp_project)
    concepts = dict(snapshot)
    async for snap in db.collection("graph_growth").stream():
        concepts.setdefault(snap.id, snap.to_dict() or {})
    urls = sources.corpus_urls(common.DATA)
    entries = [
        (snap.id, snap.to_dict() or {}) async for snap in db.collection("explanations").stream()
    ]
    contents: dict[str, dict[str, Any] | None] = {}
    corpus_docs: list[dict[str, Any]] = []
    non_corpus = 0
    async for snap in db.collection("contents").stream():
        doc = snap.to_dict() or {}
        if sources.is_corpus(doc, urls):
            contents[snap.id] = doc
            corpus_docs.append(doc)
        else:
            non_corpus += 1  # text never kept
    return {
        "concepts": concepts,
        "urls": urls,
        "entries": entries,
        "contents": contents,
        "corpus_docs": sorted(corpus_docs, key=lambda d: d["content_id"]),
        "non_corpus_articles": non_corpus,
    }


def _dump(name: str, header: str, data: Any) -> Path:
    path = common.CASES / f"{name}.yaml"
    body = yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=100)
    path.write_text(header.rstrip() + "\n" + body, encoding="utf-8")
    return path


def freeze_notes(graph: Path) -> None:
    from app.explain import service

    snapshot = {c["id"]: c for c in json.loads(graph.read_text(encoding="utf-8"))["concepts"]}
    st = asyncio.run(load_staging(snapshot))
    served = service.restate_version()
    got = sources.collect(st["entries"], st["contents"], st["concepts"], st["urls"], served)
    notes = [n.to_case() for n in got.notes]
    print(
        f"cached notes kept {len(notes)}; not corpus content {got.skipped_private};"
        f" span gone {got.skipped_unmatched}; non-corpus articles on staging"
        f" {st['non_corpus_articles']} (text not kept)"
    )
    frozen_open = open_notes(common.load_cases("faithfulness_open"))
    print("groups", Counter((n["group"], n["release"]) for n in notes + frozen_open))
    _dump(
        "finals_real_notes",
        "# Finals w2-evals: real notes. R### from the staging cache (corpus articles only);\n"
        "# O01-O07 the frozen non-business cards (hand-written notes, decision 37); F### appended\n"
        "# by evals/finals/fresh.py. Frozen by evals/finals/freeze.py before any model run.\n",
        notes + frozen_open,
    )
    cached = frozenset(e.get("span_hash") for _, e in st["entries"] if e.get("span_hash"))
    cands = span_candidates(st["corpus_docs"], st["concepts"], cached)
    nb_domains = sorted({c["domain"] for c in cands if c["domain"] not in BUSINESS_DOMAINS})
    nb = pick_spans(cands, nb_domains, len(cands), 0, None, one_per_article=False)
    want_b = TARGET_NOTES - len(notes) - len(frozen_open) - len(nb)
    b = pick_spans(cands, BUSINESS_DOMAINS, want_b, FRESH_BUSINESS_RESERVE, BUSINESS_CAP)
    spans = [s | {"id": f"S{i + 1:02d}"} for i, s in enumerate(nb + b)]
    print(
        f"fresh: {len(nb)} non-business spans (all there are), {want_b} business picks + reserves;"
        f" {Counter((s['domain'], s['reserve']) for s in spans)}"
    )
    _dump(
        "finals_fresh_spans",
        "# Finals w2-evals: spans for fresh notes. Every non-business span in the corpus (18),\n"
        f"# then business spans (≤ {BUSINESS_CAP} per domain, ≤ 1 per article per domain) to reach"
        f" {TARGET_NOTES} notes.\n"
        "# `reserve: true` replaces a span that ends definition-only, in order.\n",
        spans,
    )
    good = common.load_cases("faithfulness_good")
    bases = notes + good_bases(good) + frozen_open
    by_type = candidates_by_type(bases, EXCLUDE)
    counts = {k: len(v) for k, v in by_type.items()}
    print("dry count of valid candidates per type:", counts)
    chosen = select_adversarial(by_type)
    print("chosen per type:", Counter(c["perturbation"] for c in chosen), "total", len(chosen))
    header = (
        "# Finals w2-evals: misleading notes made in code from good notes"
        " (evals/finals/mutate.py).\n"
        f"# Bases: {len(notes)} cached real notes + G01-G25 + O01-O07."
        " Frozen before any model run.\n"
        "# Excluded after reading by eye (id: reason):\n"
        + "".join(f"#   {k}: {v}\n" for k, v in EXCLUDE.items())
    )
    _dump("finals_adversarial", header, chosen)


def freeze_order() -> None:
    notes = common.load_cases("finals_real_notes")
    if not any(n["origin"] == "fresh" for n in notes):
        raise SystemExit("run evals.finals.fresh first: the order covers all 200 notes")
    order = hallucination_order(notes)
    _dump(
        "finals_hallucination_order",
        "# Order in which Google's Hallucination metric scores notes; a run takes a prefix.\n",
        order,
    )
    print(f"order of {len(order)} ids; first 10: {order[:10]}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("notes")
    n.add_argument("--graph", type=Path, required=True, help="graph snapshot concepts.json")
    sub.add_parser("order")
    args = p.parse_args()
    if args.cmd == "notes":
        freeze_notes(args.graph.expanduser())
    else:
        freeze_order()


if __name__ == "__main__":
    main()
