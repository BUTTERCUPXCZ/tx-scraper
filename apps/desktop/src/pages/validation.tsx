import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { ArrowLeftIcon, CheckCheckIcon, CheckIcon, InfoIcon, ScaleIcon, XIcon } from "lucide-react";

import { BulkApproveDialog, type BulkScope } from "@/components/bulk-approve-dialog";
import { ChecksTable } from "@/components/checks-table";
import { Checkbox } from "@/components/ui/checkbox";
import { SourceProof } from "@/components/source-proof";
import { LawText } from "@/components/law-text";
import { FilterSelect } from "@/components/filter-select";
import { Pager } from "@/components/pager";
import { EmptyState, ErrorAlert, QueryState } from "@/components/query-state";
import { GroupBadge, ShortName } from "@/components/law-label";
import { StatusBadge } from "@/components/status-badge";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { useApi } from "@/lib/api-context";
import { useReviewerName } from "@/lib/reviewer";
import {
  LEGAL_STATUSES, REVIEW_STATUSES, label, type DocumentSummary, type Page, type ReviewHistory, type Version,
} from "@/lib/types";

const LIMIT = 25;

export function ValidationPage() {
  const api = useApi();
  const [reviewStatus, setReviewStatus] = useState<string | undefined>("pending");
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState<Set<number>>(new Set()); // version ids; kept across pages
  const [bulk, setBulk] = useState<BulkScope | null>(null);
  const toggle = (ids: number[], on: boolean) => setSelected((s) => {
    const next = new Set(s);
    for (const id of ids) if (on) next.add(id); else next.delete(id);
    return next;
  });
  const documents = useQuery({
    queryKey: ["documents", "review", reviewStatus, offset],
    queryFn: () => api.get<Page<DocumentSummary>>("/documents", { review_status: reviewStatus, limit: LIMIT, offset }),
  });

  return (
    <div className="space-y-4">
      <h1 className="font-heading text-2xl font-semibold">Validation</h1>
      <Alert>
        <InfoIcon aria-hidden />
        <AlertDescription>
          Approving confirms the stored text matches the source page. It is not a legal certification; legal status is
          recorded separately, with evidence.
        </AlertDescription>
      </Alert>
      <div className="flex flex-wrap items-center gap-2">
        <FilterSelect name="Review status" values={REVIEW_STATUSES} value={reviewStatus}
          onChange={(v) => { setReviewStatus(v); setOffset(0); }} />
        <div className="ml-auto flex gap-2">
          <Button variant="outline" disabled={selected.size === 0}
            onClick={() => setBulk({ scope: "selected", version_ids: [...selected] })}>
            <CheckIcon aria-hidden /> Approve selected ({selected.size})
          </Button>
          <Button onClick={() => setBulk({ scope: "all_passed" })}>
            <CheckCheckIcon aria-hidden /> Approve All Passed
          </Button>
        </div>
      </div>
      {bulk && <BulkApproveDialog scope={bulk} onClose={() => setBulk(null)} onDone={() => setSelected(new Set())} />}
      <QueryState query={documents} rows={5}>
        {(page) => {
          // Only versions awaiting review whose blocking checks passed can be picked; the backend re-checks anyway.
          const selectable = page.items.filter((d) => d.current_version_id !== null && d.review_status === "pending"
            && d.collection_state === "collected").map((d) => d.current_version_id!);
          const picked = selectable.filter((id) => selected.has(id)).length;
          return page.items.length === 0 ? (
            <EmptyState>Nothing here. Collected documents appear as pending until reviewed.</EmptyState>
          ) : (
            <>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-10">
                      <Checkbox aria-label="Select all on this page" disabled={selectable.length === 0}
                        checked={selectable.length > 0 && picked === selectable.length}
                        indeterminate={picked > 0 && picked < selectable.length}
                        onCheckedChange={(on) => toggle(selectable, on)} />
                    </TableHead>
                    <TableHead>Law</TableHead>
                    <TableHead>Group</TableHead>
                    <TableHead>Title</TableHead>
                    <TableHead>Quality</TableHead>
                    <TableHead>Review</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {page.items.map((d) => (
                    <TableRow key={d.id} data-state={d.current_version_id !== null && selected.has(d.current_version_id) ? "selected" : undefined}>
                      <TableCell>
                        <Checkbox aria-label={`Select ${d.identifier}`}
                          disabled={!selectable.includes(d.current_version_id ?? -1)}
                          checked={d.current_version_id !== null && selected.has(d.current_version_id)}
                          onCheckedChange={(on) => toggle([d.current_version_id!], on)} />
                      </TableCell>
                      <TableCell>
                        <Link to="/validation/$documentId" params={{ documentId: String(d.id) }} className="font-medium text-primary underline-offset-4 hover:underline">
                          {d.identifier}
                        </Link>
                        <ShortName name={d.short_name} />
                      </TableCell>
                      <TableCell><GroupBadge category={d.category} priority={d.priority} /></TableCell>
                      <TableCell className="max-w-md truncate" title={d.title ?? undefined}>{d.title ?? "—"}</TableCell>
                      <TableCell><StatusBadge status={d.collection_state} /></TableCell>
                      <TableCell><StatusBadge status={d.review_status} /></TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
              <Pager total={page.total} limit={LIMIT} offset={offset} onOffset={setOffset} />
            </>
          );
        }}
      </QueryState>
    </div>
  );
}

/** One law on its own page: the stored text beside its provenance and checks, with the review actions. */
export function ValidationReviewPage({ documentId }: { documentId: number }) {
  const api = useApi();
  const document = useQuery({
    queryKey: ["document", documentId],
    queryFn: () => api.get<DocumentSummary>(`/documents/${documentId}`),
  });
  return (
    <div className="space-y-4">
      <Link to="/validation" className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
        <ArrowLeftIcon className="size-4" aria-hidden /> Back to Validation
      </Link>
      <QueryState query={document} rows={1}>
        {(d) => (
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-3">
              <h1 className="font-heading text-2xl font-semibold">
                {d.identifier}{d.short_name && <span className="font-normal"> · {d.short_name}</span>}
              </h1>
              <GroupBadge category={d.category} priority={d.priority} />
            </div>
            {d.title && <p className="text-sm text-muted-foreground">{d.title}</p>}
          </div>
        )}
      </QueryState>
      <ReviewPanel documentId={documentId} />
    </div>
  );
}

function ReviewPanel({ documentId }: { documentId: number }) {
  const api = useApi();
  const [dialog, setDialog] = useState<"approved" | "rejected" | "legal" | null>(null);
  const versions = useQuery({
    queryKey: ["versions", documentId],
    queryFn: () => api.get<Version[]>(`/documents/${documentId}/versions`),
  });
  return (
    <QueryState query={versions}>
      {(list) => {
        // The version under review: the current one, or the newest when none is current (quarantined).
        const version = list.find((v) => v.is_current) ?? list[0];
        if (!version) return <EmptyState>No versions stored.</EmptyState>;
        const quarantined = version.failed_checks.length > 0;
        return (
          <Card>
            <CardHeader className="gap-3">
              <div className="flex flex-wrap items-center gap-3">
                <CardTitle>Version {version.id}</CardTitle>
                <StatusBadge status={version.review_status} />
                <Badge variant="outline">Legal status: {label(version.legal_status)}</Badge>
                {version.failed_checks.map((c) => <Badge key={c} variant="destructive">failed: {c}</Badge>)}
                <div className="ml-auto flex gap-2">
                  <Button disabled={quarantined} onClick={() => setDialog("approved")}
                    title={quarantined ? "A quarantined version cannot be approved" : undefined}>
                    <CheckIcon aria-hidden /> Approve
                  </Button>
                  <Button variant="outline" onClick={() => setDialog("rejected")}><XIcon aria-hidden /> Reject</Button>
                  <Button variant="outline" onClick={() => setDialog("legal")}><ScaleIcon aria-hidden /> Legal status</Button>
                </div>
              </div>
              <CardDescription>{version.section_count} blocks · read by parser {version.parser_version}</CardDescription>
              {quarantined && (
                <p className="text-sm text-destructive">Quarantined: reject it, or collect a new version once the cause is fixed.</p>
              )}
            </CardHeader>
            <CardContent className="space-y-6">
              <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_26rem]">
                <section aria-labelledby={`law-${version.id}`} className="rounded-lg border">
                  <h2 id={`law-${version.id}`} className="border-b px-4 py-2 font-heading font-semibold">
                    The law as stored
                  </h2>
                  <div className="max-h-[75vh] overflow-y-auto px-4 py-6">
                    <LawText versionId={version.id} />
                  </div>
                </section>
                <div className="space-y-4">
                  <SourceProof version={version} />
                </div>
              </div>
              <details className="rounded-md border p-3">
                <summary className="cursor-pointer text-sm font-medium">Technical details of the checks</summary>
                <div className="mt-3"><ChecksTable versionId={version.id} /></div>
              </details>
              <History versionId={version.id} />
            </CardContent>
            {(dialog === "approved" || dialog === "rejected") && (
              <ReviewDialog version={version} decision={dialog} onClose={() => setDialog(null)} />
            )}
            {dialog === "legal" && <LegalStatusDialog version={version} onClose={() => setDialog(null)} />}
          </Card>
        );
      }}
    </QueryState>
  );
}

function History({ versionId }: { versionId: number }) {
  const api = useApi();
  const history = useQuery({
    queryKey: ["reviews", versionId],
    queryFn: () => api.get<ReviewHistory>(`/versions/${versionId}/reviews`),
  });
  return (
    <section className="space-y-2">
      <h2 className="font-heading font-semibold">History</h2>
      <QueryState query={history} rows={2}>
        {(h) =>
          h.reviews.length + h.legal_status.length === 0 ? (
            <EmptyState>Not reviewed yet. Legal status unknown.</EmptyState>
          ) : (
            <ul className="space-y-2 text-sm">
              {h.reviews.map((r) => (
                <li key={`r-${r.reviewed_at}`} className="rounded-md border p-2">
                  <StatusBadge status={r.decision} /> by {r.reviewer_label}{r.method === "bulk" ? " (bulk approval)" : ""} · {new Date(r.reviewed_at).toLocaleString()}
                  {r.reason && <p className="mt-1 whitespace-pre-wrap text-muted-foreground">{r.reason}</p>}
                </li>
              ))}
              {h.legal_status.map((l) => (
                <li key={`l-${l.recorded_at}`} className="rounded-md border p-2">
                  Legal status <strong>{label(l.status)}</strong> by {l.reviewer_label} · {new Date(l.recorded_at).toLocaleString()}
                  <p className="mt-1 whitespace-pre-wrap text-muted-foreground">{l.evidence}</p>
                  {/* Shown as text only: the app never opens or fetches evidence links. */}
                  {l.evidence_url && <p className="font-mono text-xs break-all">{l.evidence_url}</p>}
                </li>
              ))}
            </ul>
          )
        }
      </QueryState>
    </section>
  );
}

function useRefreshReview(version: Version) {
  const queryClient = useQueryClient();
  return () => {
    for (const key of [["versions", version.document_id], ["reviews", version.id], ["documents"], ["summary"]]) {
      queryClient.invalidateQueries({ queryKey: key });
    }
  };
}

function ReviewDialog({ version, decision, onClose }: { version: Version; decision: "approved" | "rejected"; onClose: () => void }) {
  const api = useApi();
  const refresh = useRefreshReview(version);
  const [reviewer, setReviewer] = useReviewerName();
  const [reason, setReason] = useState("");
  const save = useMutation({
    mutationFn: () => api.post<Version>(`/versions/${version.id}/review`, {
      decision, reviewer_label: reviewer, reason: reason.trim() || undefined,
    }),
    onSuccess: () => { refresh(); onClose(); },
  });
  const submit = (event: FormEvent) => { event.preventDefault(); save.mutate(); };
  const approving = decision === "approved";
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <form onSubmit={submit} className="space-y-4">
          <DialogHeader>
            <DialogTitle>{approving ? "Approve" : "Reject"} version {version.id}</DialogTitle>
            <DialogDescription>
              {approving
                ? "Confirms the stored text matches the source page. Explain any check that warned or was not checked."
                : "The version stays stored but cannot be exported."}
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-1">
            <Label htmlFor="reviewer">Your name</Label>
            <Input id="reviewer" required maxLength={200} value={reviewer} onChange={(e) => setReviewer(e.target.value)} />
          </div>
          <div className="space-y-1">
            <Label htmlFor="reason">{approving ? "Notes" : "Reason"}</Label>
            <Textarea id="reason" required={!approving} maxLength={4000} value={reason} onChange={(e) => setReason(e.target.value)} />
          </div>
          {save.isError && <ErrorAlert error={save.error} title="Not saved" />}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
            <Button type="submit" variant={approving ? "default" : "destructive"} disabled={save.isPending}>
              {approving ? "Approve" : "Reject"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function LegalStatusDialog({ version, onClose }: { version: Version; onClose: () => void }) {
  const api = useApi();
  const refresh = useRefreshReview(version);
  const [reviewer, setReviewer] = useReviewerName();
  const [status, setStatus] = useState<string>(version.legal_status);
  const [evidence, setEvidence] = useState("");
  const [url, setUrl] = useState("");
  const save = useMutation({
    mutationFn: () => api.post<Version>(`/versions/${version.id}/legal-status`, {
      status, evidence, evidence_url: url.trim() || undefined, reviewer_label: reviewer,
    }),
    onSuccess: () => { refresh(); onClose(); },
  });
  const submit = (event: FormEvent) => { event.preventDefault(); save.mutate(); };
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <form onSubmit={submit} className="space-y-4">
          <DialogHeader>
            <DialogTitle>Legal status of version {version.id}</DialogTitle>
            <DialogDescription>Record what the law's status is and where you established it.</DialogDescription>
          </DialogHeader>
          <div className="space-y-1">
            <Label>Status</Label>
            <FilterSelect name="Legal status" values={LEGAL_STATUSES} value={status} onChange={(v) => setStatus(v ?? "unknown")} allowAll={false} />
          </div>
          <div className="space-y-1">
            <Label htmlFor="evidence">Evidence</Label>
            <Textarea id="evidence" required minLength={10} maxLength={4000} placeholder="e.g. Section 800 amended by RA 12345 (2025), Official Gazette"
              value={evidence} onChange={(e) => setEvidence(e.target.value)} />
          </div>
          <div className="space-y-1">
            <Label htmlFor="evidence_url">Evidence link (optional, https)</Label>
            <Input id="evidence_url" type="url" pattern="https://.*" value={url} onChange={(e) => setUrl(e.target.value)} />
          </div>
          <div className="space-y-1">
            <Label htmlFor="legal-reviewer">Your name</Label>
            <Input id="legal-reviewer" required maxLength={200} value={reviewer} onChange={(e) => setReviewer(e.target.value)} />
          </div>
          {save.isError && <ErrorAlert error={save.error} title="Not saved" />}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
            <Button type="submit" disabled={save.isPending}>Record</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
