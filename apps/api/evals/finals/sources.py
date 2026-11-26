"""Real notes from the staging explanation cache, with the inputs they were made from (read only).

Shared content only: `explanations` (the cache) and `contents` (the library). Never `users/`,
never `explanation_reports`. A note is used only when its article is corpus content: `source ==
"fetch"` AND its URL is in a committed corpus list (data/corpus_urls.txt, data/heldout_urls.txt).
`fetch` alone is not enough (POST /v1/content defaults to it for a URL a reader pastes). Pages
readers brought in are left out even though they hold no user id, because which pages exist
reflects what readers opened; their text is never kept, only counted.

The inputs are rebuilt the way the API builds them (app/explain/inputs.py): the demand whose
`sha1(content_id|paragraph_id|anchor.exact)` is the note's span hash (span mode), or the
paragraph whose `sha1(content_id|paragraph_id|para|text)` is (paragraph mode).
"""

from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

from app.explain.inputs import locate, sentence_at, sha1
from app.graph.taxonomy import BUSINESS_DOMAINS

PUBLIC_SOURCE = "fetch"
NOTE_PARTS = ("restatement", None)  # None: whole cards from before explain-v4 (both parts in one)
CORPUS_LISTS = ("corpus_urls.txt", "heldout_urls.txt")
DomainGroup = Literal["business", "non-business", "unknown"]


def corpus_urls(data_dir: Path) -> frozenset[str]:
    """URLs of the committed corpus lists (`url<TAB>source` lines, # comments)."""
    urls: set[str] = set()
    for name in CORPUS_LISTS:
        for line in (data_dir / name).read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.startswith("#"):
                urls.add(line.split("\t")[0].strip())
    return frozenset(urls)


def domain_group(domain: str | None) -> DomainGroup:
    if domain is None:
        return "unknown"
    return "business" if domain in BUSINESS_DOMAINS else "non-business"


@dataclass(frozen=True)
class RealNote:
    id: str
    origin: str  # "cache" or "fresh"
    release: str  # "served" (today's restatement prompt version) or "legacy"
    prompt_version: str
    writer: str | None
    content_id: str
    site: str
    paragraph_id: str
    mode: str
    span: str
    sentence: str
    paragraph: str
    concept_id: str | None
    concept_label: str | None
    concept_definition: str | None
    domain: str | None
    note: str  # "What the author is saying"

    @property
    def group(self) -> DomainGroup:
        return domain_group(self.domain)

    def to_case(self) -> dict[str, Any]:
        return asdict(self) | {"group": self.group}


def is_note(entry: Mapping[str, Any]) -> bool:
    """A verified English restatement (or an old whole card) with its text."""
    return (
        entry.get("part") in NOTE_PARTS
        and bool(entry.get("verified"))
        and bool(entry.get("author_says"))
    )


def is_corpus(content: Mapping[str, Any] | None, urls: frozenset[str]) -> bool:
    """Library content from a committed corpus list, not a page a reader brought or pasted."""
    if not content or content.get("source") != PUBLIC_SOURCE:
        return False
    return content.get("url") in urls or content.get("final_url") in urls


def _span_hash(content_id: str, paragraph_id: str, source: str) -> str:
    return sha1(f"{content_id}|{paragraph_id}|{source}")


def _domain(concept_id: str | None, concepts: Mapping[str, Mapping[str, Any]]) -> str | None:
    c = concepts.get(concept_id) if concept_id else None
    return c.get("domain") if c else None


def match(
    note_id: str,
    entry: Mapping[str, Any],
    content: Mapping[str, Any],
    concepts: Mapping[str, Mapping[str, Any]],
    served_version: str,
) -> RealNote | None:
    """The note with its inputs, or None if its span or paragraph is no longer in the article.
    `served_version` is today's restatement prompt version: other notes are tagged legacy."""
    cid, pid = entry["content_id"], entry["paragraph_id"]
    para = next((p for p in content.get("paragraphs", []) if p.get("id") == pid), None)
    if para is None:
        return None
    text = para["text"]
    if entry.get("mode") == "paragraph":
        if _span_hash(cid, pid, f"para|{text}") != entry.get("span_hash"):
            return None
        linked = [
            d for d in content.get("demands", [])
            if d.get("paragraph_id") == pid and d.get("target_id") in concepts
        ]  # fmt: skip
        top = min(linked, key=lambda d: (-d.get("salience", 0), d["target_id"]), default=None)
        concept_id = top["target_id"] if top else None
        span, sentence = text, text
    else:
        demand = next(
            (
                d for d in content.get("demands", [])
                if d.get("paragraph_id") == pid
                and _span_hash(cid, pid, d["anchor"]["exact"]) == entry.get("span_hash")
            ),
            None,
        )  # fmt: skip
        if demand is None:
            return None
        span = demand["anchor"]["exact"]
        sentence = sentence_at(text, max(locate(text, span, demand["anchor"].get("prefix", "")), 0))
        concept_id = entry.get("concept_id") or demand.get("target_id")
    concept = concepts.get(concept_id) if concept_id else None
    return RealNote(
        id=note_id,
        origin="cache",
        release="served"
        if entry.get("part") == "restatement" and entry.get("prompt_version") == served_version
        else "legacy",
        prompt_version=entry.get("prompt_version", ""),
        writer=(entry.get("models") or {}).get("generate"),
        content_id=cid,
        site=content.get("site", ""),
        paragraph_id=pid,
        mode=entry.get("mode", "span"),
        span=span,
        sentence=sentence,
        paragraph=text,
        concept_id=concept_id,
        concept_label=concept.get("label") if concept else None,
        concept_definition=concept.get("definition") if concept else None,
        domain=_domain(concept_id, concepts),
        note=entry["author_says"],
    )


@dataclass(frozen=True)
class Collected:
    notes: list[RealNote]
    skipped_private: int  # not corpus content: brought in or pasted by readers, or gone
    skipped_unmatched: int  # span or paragraph no longer in the article


def collect(
    entries: Iterable[tuple[str, Mapping[str, Any]]],
    contents: Mapping[str, Mapping[str, Any] | None],
    concepts: Mapping[str, Mapping[str, Any]],
    urls: frozenset[str],
    served_version: str,
) -> Collected:
    """Every usable note, ordered by cache key, numbered R001… in that order."""
    notes: list[RealNote] = []
    private = unmatched = 0
    for _key, entry in sorted(entries, key=lambda kv: kv[0]):
        if not is_note(entry):
            continue
        content = contents.get(entry["content_id"])
        if not is_corpus(content, urls):
            private += 1
            continue
        note = match(f"R{len(notes) + 1:03d}", entry, content, concepts, served_version)  # type: ignore[arg-type]
        if note is None:
            unmatched += 1
            continue
        notes.append(note)
    return Collected(notes, private, unmatched)
