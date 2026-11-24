"""Coverage of one page: how many of the terms we found can get a note (finals w1-verifier).

"12 of 14 terms recognised" tells a quiet page apart: quiet because the reader knows the ideas,
or quiet because we could not link them to the glossary. Pure, and about the content only:
nothing here depends on who is reading.
"""

from dataclasses import dataclass

from app.graph.build import normalize_label
from app.graph.graph import ConceptGraph
from app.ingest.models import ContentDoc


@dataclass(frozen=True)
class Coverage:
    recognised: int  # distinct terms linked to a glossary concept (these can get a note)
    found: int  # distinct terms extracted from the page


def coverage(doc: ContentDoc, graph: ConceptGraph) -> Coverage:
    """Terms are counted once by their normalised label; a term is recognised when any of its
    occurrences is linked to a concept the graph holds."""
    linked: dict[str, bool] = {}
    for d in doc.demands:
        key = normalize_label(d.label)
        is_linked = d.target_id is not None and graph.get(d.target_id) is not None
        linked[key] = linked.get(key, False) or is_linked
    return Coverage(recognised=sum(linked.values()), found=len(linked))
