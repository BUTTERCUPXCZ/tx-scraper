import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent } from "react";

import { ErrorAlert, QueryState } from "@/components/query-state";
import { Button } from "@/components/ui/button";
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useApi } from "@/lib/api-context";
import { useReviewerName } from "@/lib/reviewer";

export type BulkScope = { scope: "all_passed" } | { scope: "selected"; version_ids: number[] };

interface BulkItem {
  version_id: number;
  identifier: string | null;
  short_name: string | null;
  reason: "needs_attention" | "check_by_eye" | "already_reviewed" | "not_current" | null;
  checks: string[];
}

const WHY: Record<NonNullable<BulkItem["reason"]>, string> = {
  needs_attention: "Needs attention: a blocking check failed",
  check_by_eye: "Check by eye: review it on its own page",
  already_reviewed: "Already reviewed",
  not_current: "Not the version under review",
};

/** Shows what bulk approval would do (eligible and excluded counts, with reasons), then approves on confirmation.
 * The backend decides again when approving; the result shown afterwards is what was actually saved. */
export function BulkApproveDialog({ scope, onClose, onDone }: { scope: BulkScope; onClose: () => void; onDone: () => void }) {
  const api = useApi();
  const queryClient = useQueryClient();
  const [reviewer, setReviewer] = useReviewerName();
  const plan = useQuery({
    queryKey: ["bulk-preview", scope],
    queryFn: () => api.post<{ eligible: BulkItem[]; excluded: BulkItem[] }>("/reviews/bulk/preview", scope),
    gcTime: 0,
  });
  const approve = useMutation({
    mutationFn: () => api.post<{ approved: BulkItem[]; excluded: BulkItem[] }>("/reviews/bulk", { ...scope, reviewer_label: reviewer }),
    onSuccess: () => { void queryClient.invalidateQueries(); onDone(); },
  });
  const submit = (event: FormEvent) => { event.preventDefault(); approve.mutate(); };
  const title = scope.scope === "all_passed" ? "Approve all passed" : "Approve selected";

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-lg">
        {approve.isSuccess ? (
          <>
            <DialogHeader>
              <DialogTitle>Approved {approve.data.approved.length}</DialogTitle>
              <DialogDescription>
                {approve.data.excluded.length} left for investigation. Legal status was not changed.
              </DialogDescription>
            </DialogHeader>
            <Excluded items={approve.data.excluded} />
            <DialogFooter><Button onClick={onClose}>Done</Button></DialogFooter>
          </>
        ) : (
          <form onSubmit={submit} className="space-y-4">
            <DialogHeader>
              <DialogTitle>{title}</DialogTitle>
              <DialogDescription>
                Approves only laws where every automatic check passed. This confirms the stored text matches the source
                page; it does not mark any law as legally verified or currently in force.
              </DialogDescription>
            </DialogHeader>
            <QueryState query={plan} rows={2}>
              {(p) => (
                <div className="space-y-3">
                  <dl className="grid grid-cols-2 gap-3 text-sm">
                    <div className="rounded-md border p-3">
                      <dt className="text-muted-foreground">Will be approved</dt>
                      <dd className="text-2xl font-semibold tabular-nums">{p.eligible.length}</dd>
                    </div>
                    <div className="rounded-md border p-3">
                      <dt className="text-muted-foreground">Excluded</dt>
                      <dd className="text-2xl font-semibold tabular-nums">{p.excluded.length}</dd>
                    </div>
                  </dl>
                  <Excluded items={p.excluded} />
                </div>
              )}
            </QueryState>
            <div className="space-y-1">
              <Label htmlFor="bulk-reviewer">Your name</Label>
              <Input id="bulk-reviewer" required maxLength={200} value={reviewer} onChange={(e) => setReviewer(e.target.value)} />
            </div>
            {approve.isError && <ErrorAlert error={approve.error} title="Nothing was approved" />}
            <DialogFooter>
              <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
              <Button type="submit" disabled={approve.isPending || !plan.data?.eligible.length}>
                Approve {plan.data?.eligible.length ?? ""}
              </Button>
            </DialogFooter>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}

function Excluded({ items }: { items: BulkItem[] }) {
  if (items.length === 0) return null;
  return (
    <details className="rounded-md border p-3 text-sm">
      <summary className="cursor-pointer font-medium">Why {items.length} {items.length === 1 ? "is" : "are"} excluded</summary>
      <ul className="mt-2 max-h-48 space-y-1 overflow-y-auto">
        {items.map((i) => (
          <li key={i.version_id}>
            <span className="font-medium">{i.identifier ?? `Version ${i.version_id}`}</span>
            {i.short_name && <span className="text-muted-foreground"> · {i.short_name}</span>}
            <span className="block text-xs text-muted-foreground">
              {i.reason ? WHY[i.reason] : ""}{i.checks.length ? ` (${i.checks.join(", ")})` : ""}
            </span>
          </li>
        ))}
      </ul>
    </details>
  );
}
