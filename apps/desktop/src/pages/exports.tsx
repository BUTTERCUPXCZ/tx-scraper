import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FolderDownIcon, InfoIcon, PackageIcon } from "lucide-react";

import { FilterSelect } from "@/components/filter-select";
import { EmptyState, ErrorAlert, QueryState } from "@/components/query-state";
import { ShortName } from "@/components/law-label";
import { StatusBadge } from "@/components/status-badge";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ApiError } from "@/lib/api";
import { useApi } from "@/lib/api-context";
import { saveExport } from "@/lib/save-export";
import { EXPORT_FORMATS, label, type DocumentSummary, type ExportView, type Page } from "@/lib/types";

export const EXPORT_POLL_MS = 1000;

export function ExportsPage() {
  const api = useApi();
  const [shown, setShown] = useState<string | null>(null);
  const history = useQuery({
    queryKey: ["exports"],
    queryFn: () => api.get<Page<ExportView>>("/exports", { limit: 20 }),
    refetchInterval: (q) => (q.state.data?.items.some((e) => e.status === "running") ? EXPORT_POLL_MS : false),
  });
  const detail = history.data?.items.find((e) => e.export_id === shown);

  return (
    <div className="space-y-6">
      <h1 className="font-heading text-2xl font-semibold">Exports</h1>
      <NewExport onStarted={setShown} />
      <section className="space-y-2">
        <h2 className="font-heading text-lg font-semibold">History</h2>
        <QueryState query={history}>
          {(page) =>
            page.items.length === 0 ? (
              <EmptyState>No exports yet.</EmptyState>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Created</TableHead>
                    <TableHead>Format</TableHead>
                    <TableHead className="text-right">Documents</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead><span className="sr-only">Actions</span></TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {page.items.map((e) => (
                    <TableRow key={e.export_id} data-state={e.export_id === shown ? "selected" : undefined}>
                      <TableCell>{new Date(e.created_at).toLocaleString()}</TableCell>
                      <TableCell>{label(e.format)}</TableCell>
                      <TableCell className="text-right tabular-nums">{e.version_ids.length}</TableCell>
                      <TableCell>
                        <StatusBadge status={e.status} />
                        {e.error && <p className="mt-1 max-w-md text-xs text-destructive">{e.error}</p>}
                      </TableCell>
                      <TableCell className="text-right">
                        {e.status === "completed" && (
                          <Button variant="ghost" size="sm" onClick={() => setShown(e.export_id)}>Details</Button>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )
          }
        </QueryState>
      </section>
      {detail?.manifest && <ExportDetail view={detail} />}
    </div>
  );
}

function NewExport({ onStarted }: { onStarted: (exportId: string) => void }) {
  const api = useApi();
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [format, setFormat] = useState<string>("jsonl");
  // shortcut: one page of 200 approved documents (the API maximum); page it past 200.
  const approved = useQuery({
    queryKey: ["documents", "review", "approved", "all"],
    queryFn: () => api.get<Page<DocumentSummary>>("/documents", { review_status: "approved", limit: 200 }),
  });
  const start = useMutation({
    mutationFn: () => api.post<{ export_id: string }>("/exports", { version_ids: [...selected], format }),
    onSuccess: ({ export_id }) => {
      setSelected(new Set());
      queryClient.invalidateQueries({ queryKey: ["exports"] });
      onStarted(export_id);
    },
  });
  const toggle = (id: number) =>
    setSelected((s) => {
      const next = new Set(s);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  const refused = start.error instanceof ApiError ? (start.error.details.versions as { version_id: number; reason: string }[] | undefined) : undefined;

  return (
    <Card>
      <CardHeader>
        <CardTitle>New export</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <Alert>
          <InfoIcon aria-hidden />
          <AlertDescription>
            Only approved versions can be exported. Text is written exactly as stored, with a manifest of file hashes and
            the amendment links between the exported Acts.
          </AlertDescription>
        </Alert>
        <QueryState query={approved}>
          {(page) => {
            const exportable = page.items.filter((d) => d.current_version_id !== null);
            return exportable.length === 0 ? (
              <EmptyState>No approved documents yet. Approve versions on the Validation page.</EmptyState>
            ) : (
              <>
                <div className="flex flex-wrap items-center gap-2">
                  <Button variant="outline" size="sm" onClick={() => setSelected(new Set(exportable.map((d) => d.current_version_id!)))}>
                    Select all
                  </Button>
                  <Button variant="outline" size="sm" onClick={() => setSelected(new Set())}>Clear</Button>
                  <div className="ml-auto flex items-center gap-2">
                    <FilterSelect name="Format" values={EXPORT_FORMATS} value={format} onChange={(v) => setFormat(v ?? "jsonl")} allowAll={false} />
                    <Button disabled={selected.size === 0 || start.isPending} onClick={() => start.mutate()}>
                      <PackageIcon aria-hidden /> Export ({selected.size})
                    </Button>
                  </div>
                </div>
                {start.isError && <ErrorAlert error={start.error} title="Export not started" />}
                {refused && (
                  <ul className="list-disc pl-6 text-sm text-destructive">
                    {refused.map((r) => <li key={r.version_id}>Version {r.version_id}: {label(r.reason).toLowerCase()}</li>)}
                  </ul>
                )}
                <ul className="grid max-h-64 gap-1 overflow-y-auto rounded-md border p-2 sm:grid-cols-2 lg:grid-cols-3">
                  {exportable.map((d) => (
                    <li key={d.id}>
                      <label className="flex items-center gap-2 rounded px-2 py-1 text-sm hover:bg-muted">
                        <Checkbox checked={selected.has(d.current_version_id!)} onCheckedChange={() => toggle(d.current_version_id!)} />
                        <span className="flex-1">{d.identifier}<ShortName name={d.short_name} /></span>
                        <span className="text-xs text-muted-foreground">v{d.current_version_id}</span>
                      </label>
                    </li>
                  ))}
                </ul>
              </>
            );
          }}
        </QueryState>
      </CardContent>
    </Card>
  );
}

function ExportDetail({ view }: { view: ExportView }) {
  const manifest = view.manifest!;
  const save = useMutation({ mutationFn: () => saveExport(view.export_id) });
  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-center gap-3">
        <CardTitle>Export {view.export_id.slice(0, 8)}</CardTitle>
        <span className="text-sm text-muted-foreground">
          {label(view.format)} · {manifest.record_counts.documents} documents · {manifest.record_counts.records} records ·{" "}
          {manifest.record_counts.links} links
        </span>
        <Button className="ml-auto" disabled={save.isPending} onClick={() => save.mutate()}>
          <FolderDownIcon aria-hidden /> Save to folder…
        </Button>
      </CardHeader>
      <CardContent className="space-y-3">
        {save.isSuccess && save.data && <p role="status" className="text-sm">Saved to <span className="font-mono break-all">{save.data}</span></p>}
        {save.isError && <ErrorAlert error={save.error} title="Not saved" />}
        <p className="text-xs text-muted-foreground">{manifest.legal_status_warning}</p>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>File</TableHead>
              <TableHead className="text-right">Bytes</TableHead>
              <TableHead>SHA-256</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {manifest.files.map((f) => (
              <TableRow key={f.name}>
                <TableCell className="font-mono text-xs">{f.name}</TableCell>
                <TableCell className="text-right tabular-nums">{f.bytes}</TableCell>
                <TableCell className="font-mono text-xs break-all">{f.sha256}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        <p className="text-xs text-muted-foreground">In the app's data folder: {view.relative_path}</p>
      </CardContent>
    </Card>
  );
}
