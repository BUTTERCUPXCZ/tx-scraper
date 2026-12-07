import { useState } from "react";
import { useQuery } from "@tanstack/react-query";

import { FilterSelect } from "@/components/filter-select";
import { Pager } from "@/components/pager";
import { EmptyState, QueryState } from "@/components/query-state";
import { ChecksTable } from "@/components/checks-table";
import { SourceProof } from "@/components/source-proof";
import { DetailSection } from "@/components/detail-section";
import { GroupBadge, ShortName } from "@/components/law-label";
import { StatusBadge } from "@/components/status-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useApi } from "@/lib/api-context";
import {
  DOCUMENT_TYPES, label, type DocumentSummary, type Page, type RawPreview, type Section, type Version,
} from "@/lib/types";

const DOC_LIMIT = 25;
const SECTION_LIMIT = 50;
export const RAW_WINDOW = 20_000;

export function DatasetsPage() {
  const api = useApi();
  const [q, setQ] = useState("");
  const [documentType, setDocumentType] = useState<string | undefined>();
  const [offset, setOffset] = useState(0);
  const [documentId, setDocumentId] = useState<number | null>(null);
  const documents = useQuery({
    queryKey: ["documents", q, documentType, offset],
    queryFn: () => api.get<Page<DocumentSummary>>("/documents", { q, document_type: documentType, limit: DOC_LIMIT, offset }),
  });

  return (
    <div className="space-y-4">
      <h1 className="font-heading text-2xl font-semibold">Datasets</h1>
      <div className="flex flex-wrap gap-2">
        <Input aria-label="Search documents" placeholder="Search identifier or title…" className="w-72" value={q}
          onChange={(e) => { setQ(e.target.value); setOffset(0); }} />
        <FilterSelect name="Document type" values={DOCUMENT_TYPES} value={documentType}
          onChange={(v) => { setDocumentType(v); setOffset(0); }} />
      </div>
      <QueryState query={documents} rows={6}>
        {(page) =>
          page.items.length === 0 ? (
            <EmptyState>No collected documents match. Collect some from Scraping.</EmptyState>
          ) : (
            <>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Law</TableHead>
                    <TableHead>Group</TableHead>
                    <TableHead>Title</TableHead>
                    <TableHead>State</TableHead>
                    <TableHead>Review</TableHead>
                    <TableHead className="text-right">Versions</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {page.items.map((d) => (
                    <TableRow key={d.id} data-state={d.id === documentId ? "selected" : undefined}>
                      <TableCell>
                        <Button variant="link" className="h-auto p-0" onClick={() => setDocumentId(d.id)}>{d.identifier}</Button>
                        <ShortName name={d.short_name} />
                      </TableCell>
                      <TableCell><GroupBadge category={d.category} priority={d.priority} /></TableCell>
                      <TableCell className="max-w-md truncate" title={d.title ?? undefined}>{d.title ?? "—"}</TableCell>
                      <TableCell><StatusBadge status={d.collection_state} /></TableCell>
                      <TableCell><StatusBadge status={d.review_status} /></TableCell>
                      <TableCell className="text-right tabular-nums">{d.version_count}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
              <Pager total={page.total} limit={DOC_LIMIT} offset={offset} onOffset={setOffset} />
            </>
          )
        }
      </QueryState>
      {documentId !== null && <DetailSection key={documentId} label="Document"><DocumentDetail documentId={documentId} /></DetailSection>}
    </div>
  );
}

function DocumentDetail({ documentId }: { documentId: number }) {
  const api = useApi();
  const [versionId, setVersionId] = useState<number | null>(null);
  const versions = useQuery({
    queryKey: ["versions", documentId],
    queryFn: () => api.get<Version[]>(`/documents/${documentId}/versions`),
  });
  return (
    <QueryState query={versions}>
      {(list) => {
        // Default to the current version; a quarantined document has none, so show its newest for inspection.
        const version = list.find((v) => v.id === versionId) ?? list.find((v) => v.is_current) ?? list[0];
        if (!version) return <EmptyState>No versions stored.</EmptyState>;
        const items = list.map((v) => ({
          value: String(v.id),
          label: `Version ${v.id} · ${new Date(v.fetched_at).toLocaleDateString()}${v.is_current ? " · current" : ""}${v.failed_checks.length ? " · quarantined" : ""}`,
        }));
        return (
          <Card>
            <CardHeader className="gap-3">
              <div className="flex flex-wrap items-center gap-3">
                <CardTitle>Version {version.id}</CardTitle>
                {version.is_current && <Badge>Current</Badge>}
                <StatusBadge status={version.review_status} />
                <Badge variant="outline">Legal status: {label(version.legal_status)}</Badge>
                {version.failed_checks.map((c) => <Badge key={c} variant="destructive">failed: {c}</Badge>)}
                <Select items={items} value={String(version.id)} onValueChange={(v) => setVersionId(Number(v))}>
                  <SelectTrigger aria-label="Version" className="ml-auto min-w-64"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    {items.map((i) => <SelectItem key={i.value} value={i.value}>{i.label}</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
              <CardDescription>
                {version.section_count} blocks · read by parser {version.parser_version}
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <SourceProof version={version} />
              <Tabs defaultValue="sections">
                <TabsList>
                  <TabsTrigger value="sections">Sections</TabsTrigger>
                  <TabsTrigger value="checks">Check details</TabsTrigger>
                  <TabsTrigger value="raw">Raw source</TabsTrigger>
                </TabsList>
                <TabsContent value="sections"><Sections key={version.id} versionId={version.id} /></TabsContent>
                <TabsContent value="checks"><ChecksTable versionId={version.id} /></TabsContent>
                <TabsContent value="raw"><Raw key={version.id} versionId={version.id} /></TabsContent>
              </Tabs>
            </CardContent>
          </Card>
        );
      }}
    </QueryState>
  );
}

function Sections({ versionId }: { versionId: number }) {
  const api = useApi();
  const [offset, setOffset] = useState(0);
  const sections = useQuery({
    queryKey: ["sections", versionId, offset],
    queryFn: () => api.get<Page<Section>>(`/versions/${versionId}/sections`, { limit: SECTION_LIMIT, offset }),
  });
  return (
    <QueryState query={sections} rows={6}>
      {(page) => (
        <div className="space-y-3">
          <ol className="space-y-3">
            {page.items.map((s) => (
              <li key={s.ordinal} className="rounded-md border p-3">
                <p className="mb-1 flex flex-wrap gap-2 text-xs text-muted-foreground">
                  <span>#{s.ordinal}</span>
                  <span>{label(s.block_type)}</span>
                  {s.section_label && <span className="font-medium text-foreground">{s.section_label}</span>}
                  {s.title_path.length > 0 && <span>{s.title_path.join(" › ")}</span>}
                </p>
                {/* Stored text exactly as extracted; React renders it as text. */}
                <p className="whitespace-pre-wrap text-sm">{s.content}</p>
              </li>
            ))}
          </ol>
          <Pager total={page.total} limit={SECTION_LIMIT} offset={offset} onOffset={setOffset} />
        </div>
      )}
    </QueryState>
  );
}

/** The stored page source, shown as text in windows. Never rendered as HTML: no innerHTML, no iframe (docs/09). */
function Raw({ versionId }: { versionId: number }) {
  const api = useApi();
  const [start, setStart] = useState(0);
  const raw = useQuery({
    queryKey: ["raw", versionId, start],
    queryFn: () => api.get<RawPreview>(`/versions/${versionId}/raw`, { start, length: RAW_WINDOW }),
  });
  return (
    <QueryState query={raw}>
      {(r) => (
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
            <span>
              Characters {r.total_characters === 0 ? 0 : r.start + 1}–{r.start + r.text.length} of {r.total_characters} ·{" "}
              {r.byte_size} bytes · {r.content_type}
            </span>
            <Button variant="outline" size="sm" className="ml-auto" disabled={start === 0}
              onClick={() => setStart(Math.max(0, start - RAW_WINDOW))}>Previous</Button>
            <Button variant="outline" size="sm" disabled={r.start + r.text.length >= r.total_characters}
              onClick={() => setStart(start + RAW_WINDOW)}>Next</Button>
          </div>
          <pre data-testid="raw-text" className="max-h-[32rem] overflow-auto rounded-md border bg-muted p-3 text-xs whitespace-pre-wrap break-all">
            {r.text}
          </pre>
        </div>
      )}
    </QueryState>
  );
}
