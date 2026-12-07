import { useQuery } from "@tanstack/react-query";

import { QueryState } from "@/components/query-state";
import type { ApiClient } from "@/lib/api";
import { useApi } from "@/lib/api-context";
import type { Page, Section } from "@/lib/types";

const PAGE = 200; // the API's maximum page size

async function allSections(api: ApiClient, versionId: number): Promise<Section[]> {
  const items: Section[] = [];
  for (let offset = 0; ; offset += PAGE) {
    const page = await api.get<Page<Section>>(`/versions/${versionId}/sections`, { limit: PAGE, offset });
    items.push(...page.items);
    if (page.items.length === 0 || items.length >= page.total) return items;
  }
}

/**
 * The stored text laid out like the law page, so a reviewer can read it against Lawphil. Rendered as plain text only:
 * the scraped HTML is never shown or executed, and the words are exactly the stored ones.
 */
export function LawText({ versionId }: { versionId: number }) {
  const api = useApi();
  const sections = useQuery({ queryKey: ["all-sections", versionId], queryFn: () => allSections(api, versionId) });
  return (
    <QueryState query={sections} rows={10}>
      {(blocks) => (
        <article aria-label="Law text" className="mx-auto max-w-3xl space-y-4 text-sm leading-relaxed">
          {blocks.map((b) => <Block key={b.ordinal} block={b} />)}
        </article>
      )}
    </QueryState>
  );
}

function Block({ block }: { block: Section }) {
  const text = "whitespace-pre-line break-words";
  if (block.block_type === "caption" || block.block_type === "heading") {
    return <p className={`${text} pt-2 text-center font-semibold`}>{block.content}</p>;
  }
  const label = block.section_label;
  if (block.block_type === "section" && label && block.content.startsWith(label)) {
    return (
      <p className={`${text} text-justify`}>
        <strong>{label}</strong>{block.content.slice(label.length)}
      </p>
    );
  }
  return <p className={`${text} ${block.block_type === "attestation" ? "pt-4" : ""}`}>{block.content}</p>;
}
