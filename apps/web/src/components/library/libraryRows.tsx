import type { ContentSummary } from "../../lib/api";
import { domainLabel, formatDate, readingMinutes, sourceName } from "../../lib/format";
import { ArticleImage } from "../ArticleImage";
import { Row } from "./Row";

/** A corpus article as a feed row (Topics and Saved tabs). */
export function LibraryRow({
  item, href, saved, onSave, ready = false,
}: { item: ContentSummary; href: string; saved: boolean; onSave: () => void; ready?: boolean }) {  // prettier-ignore
  const date = formatDate(item.published);
  const media = item.format === "video" || item.format === "podcast";
  return (
    <Row
      source={sourceName(item.site)}
      context={item.domain ? `in ${domainLabel(item.domain)}` : ""}
      title={item.title}
      href={href}
      subtitle={item.description}
      time={media ? (date ?? "") : `${readingMinutes(item.word_count)} min read${date ? ` · ${date}` : ""}`}
      badge={item.format === "video" ? "Video" : item.format === "podcast" ? "Podcast" : null}
      newCount={item.concepts_new}
      ready={ready}
      saved={saved}
      onSave={onSave}
      thumbnail={
        item.image ? (
          <ArticleImage src={item.image} site={item.site} domain={item.domain} width={120} height={120} className="row__img" />
        ) : null
      }
    />
  );
}
