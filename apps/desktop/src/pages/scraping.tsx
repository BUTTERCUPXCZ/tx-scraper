import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { PlayIcon, RotateCcwIcon, SquareIcon } from "lucide-react";

import { Pager } from "@/components/pager";
import { EmptyState, ErrorAlert, QueryState } from "@/components/query-state";
import { ShortName } from "@/components/law-label";
import { StatusBadge } from "@/components/status-badge";
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter,
  AlertDialogHeader, AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Progress } from "@/components/ui/progress";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useApi } from "@/lib/api-context";
import { ACTIVE_JOB_STATUSES, label, type JobItem, type JobProgress, type Page, type RegistryEntry } from "@/lib/types";

/** How often a running job is polled (SSE comes later, docs/07). */
export const POLL_MS = 1000;
const ITEM_LIMIT = 50;

const isActive = (job: JobProgress) => ACTIVE_JOB_STATUSES.includes(job.status);

export function ScrapingPage() {
  const api = useApi();
  const [selectedJob, setSelectedJob] = useState<number | null>(null);
  const jobs = useQuery({
    queryKey: ["jobs", { limit: 10, offset: 0 }],
    queryFn: () => api.get<Page<JobProgress>>("/scraping/jobs", { limit: 10 }),
    refetchInterval: (q) => (q.state.data?.items.some(isActive) ? POLL_MS : false),
  });
  const shownJob = selectedJob ?? jobs.data?.items[0]?.job_id ?? null;

  return (
    <div className="space-y-6">
      <h1 className="font-heading text-2xl font-semibold">Scraping</h1>
      <NewBatch onStarted={setSelectedJob} />
      <section className="grid gap-6 xl:grid-cols-[18rem_1fr]">
        <div className="space-y-2">
          <h2 className="font-heading text-lg font-semibold">Jobs</h2>
          <QueryState query={jobs}>
            {(page) =>
              page.items.length === 0 ? (
                <EmptyState>No jobs yet.</EmptyState>
              ) : (
                <ul className="space-y-1">
                  {page.items.map((job) => (
                    <li key={job.job_id}>
                      <Button
                        variant={job.job_id === shownJob ? "secondary" : "ghost"}
                        className="w-full justify-between"
                        aria-current={job.job_id === shownJob}
                        onClick={() => setSelectedJob(job.job_id)}
                      >
                        <span>Job #{job.job_id}</span>
                        <StatusBadge status={job.status} />
                      </Button>
                    </li>
                  ))}
                </ul>
              )
            }
          </QueryState>
        </div>
        {shownJob !== null && <JobDetail jobId={shownJob} onRetried={setSelectedJob} />}
      </section>
    </div>
  );
}

function NewBatch({ onStarted }: { onStarted: (jobId: number) => void }) {
  const api = useApi();
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState<Set<number>>(new Set());
  // shortcut: one page of 200 enabled entries (the API maximum); the registry holds ~40. Page it past 200.
  const entries = useQuery({
    queryKey: ["registry", { enabled: true, limit: 200 }],
    queryFn: () => api.get<Page<RegistryEntry>>("/registry", { enabled: true, limit: 200 }),
  });
  const start = useMutation({
    mutationFn: () => api.post<{ job_id: number }>("/scraping/jobs", { registry_ids: [...selected] }),
    onSuccess: ({ job_id }) => {
      setSelected(new Set());
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
      queryClient.invalidateQueries({ queryKey: ["summary"] });
      onStarted(job_id);
    },
  });
  const toggle = (id: number) =>
    setSelected((s) => {
      const next = new Set(s);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  const pick = (items: RegistryEntry[]) => setSelected(new Set(items.map((e) => e.id)));

  return (
    <Card>
      <CardHeader>
        <CardTitle>New batch</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <BatchEstimate count={selected.size} />
        <QueryState query={entries}>
          {(page) =>
            page.items.length === 0 ? (
              <EmptyState>
                No laws to download yet. Load the list from the <Link to="/" className="underline">Dashboard</Link> first.
              </EmptyState>
            ) : (
              <>
                <div className="flex flex-wrap items-center gap-2">
                  <Button variant="outline" size="sm" onClick={() => pick(page.items.filter((e) => e.collection_state !== "collected"))}>
                    Select not yet collected
                  </Button>
                  <Button variant="outline" size="sm" onClick={() => pick(page.items)}>Select all</Button>
                  <Button variant="outline" size="sm" onClick={() => pick([])}>Clear</Button>
                  <Button className="ml-auto" disabled={selected.size === 0 || start.isPending} onClick={() => start.mutate()}>
                    <PlayIcon aria-hidden /> Start batch ({selected.size})
                  </Button>
                </div>
                {start.isError && <ErrorAlert error={start.error} title="Batch not started" />}
                <ul className="grid max-h-64 gap-1 overflow-y-auto rounded-md border p-2 sm:grid-cols-2 lg:grid-cols-3">
                  {page.items.map((e) => (
                    <li key={e.id}>
                      <label className="flex items-center gap-2 rounded px-2 py-1 text-sm hover:bg-muted">
                        <Checkbox checked={selected.has(e.id)} onCheckedChange={() => toggle(e.id)} />
                        <span className="flex-1">{e.identifier}<ShortName name={e.short_name} /></span>
                        <StatusBadge status={e.collection_state} />
                      </label>
                    </li>
                  ))}
                </ul>
              </>
            )
          }
        </QueryState>
      </CardContent>
    </Card>
  );
}

function JobDetail({ jobId, onRetried }: { jobId: number; onRetried: (jobId: number) => void }) {
  const api = useApi();
  const queryClient = useQueryClient();
  const [offset, setOffset] = useState(0);
  const [confirming, setConfirming] = useState(false);
  const job = useQuery({
    queryKey: ["job", jobId],
    queryFn: () => api.get<JobProgress>(`/scraping/jobs/${jobId}`),
    refetchInterval: (q) => (q.state.data && isActive(q.state.data) ? POLL_MS : false),
  });
  const active = job.data ? isActive(job.data) : false;
  const items = useQuery({
    queryKey: ["job-items", jobId, offset],
    queryFn: () => api.get<Page<JobItem>>(`/scraping/jobs/${jobId}/items`, { limit: ITEM_LIMIT, offset }),
    refetchInterval: active ? POLL_MS : false,
  });
  const refresh = () => {
    for (const key of [["job", jobId], ["jobs"], ["summary"], ["registry"]]) queryClient.invalidateQueries({ queryKey: key });
  };
  const cancel = useMutation({ mutationFn: () => api.post<JobProgress>(`/scraping/jobs/${jobId}/cancel`), onSettled: refresh });
  const retry = useMutation({
    mutationFn: () => api.post<{ job_id: number }>(`/scraping/jobs/${jobId}/retry`),
    onSuccess: ({ job_id }) => onRetried(job_id),
    onSettled: refresh,
  });

  return (
    <Card>
      <QueryState query={job}>
        {(j) => (
          <>
            <CardHeader className="flex flex-row items-center gap-3">
              <CardTitle>Job #{j.job_id}</CardTitle>
              <StatusBadge status={j.status} />
              <div className="ml-auto flex gap-2">
                {active && (
                  <Button variant="outline" disabled={j.cancel_requested || cancel.isPending} onClick={() => setConfirming(true)}>
                    <SquareIcon aria-hidden /> {j.cancel_requested ? "Cancelling…" : "Cancel"}
                  </Button>
                )}
                {!active && j.succeeded < j.total && (
                  <Button variant="outline" disabled={retry.isPending} onClick={() => retry.mutate()}>
                    <RotateCcwIcon aria-hidden /> Retry unfinished
                  </Button>
                )}
              </div>
            </CardHeader>
            <CardContent className="space-y-4">
              <Progress value={j.total ? (100 * j.done) / j.total : 0} aria-label="Job progress" />
              <p className="text-sm text-muted-foreground">
                {j.done} of {j.total} done · {j.succeeded} succeeded
                {Object.entries(j.by_status).map(([status, n]) => ` · ${n} ${label(status).toLowerCase()}`).join("")}
              </p>
              {cancel.isError && <ErrorAlert error={cancel.error} title="Not cancelled" />}
              {retry.isError && <ErrorAlert error={retry.error} title="Not retried" />}
              <QueryState query={items}>
                {(page) => (
                  <>
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead>Entry</TableHead>
                          <TableHead>Status</TableHead>
                          <TableHead className="text-right">Attempts</TableHead>
                          <TableHead>Problem</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {page.items.map((item) => (
                          <TableRow key={item.item_id}>
                            <TableCell className="font-medium">{item.identifier}</TableCell>
                            <TableCell>
                              <StatusBadge status={item.status} />
                              {item.source_key === "elibrary" && (
                                <Badge variant="outline" className="ml-2" title="Lawphil had no page; collected from the Supreme Court E-Library">
                                  from E-Library
                                </Badge>
                              )}
                            </TableCell>
                            <TableCell className="text-right tabular-nums">{item.attempt_count}</TableCell>
                            <TableCell className="max-w-md truncate text-sm text-muted-foreground" title={item.error_message ?? undefined}>
                              {item.error_code && `${item.error_code}: ${item.error_message ?? ""}`}
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                    <Pager total={page.total} limit={ITEM_LIMIT} offset={offset} onOffset={setOffset} />
                  </>
                )}
              </QueryState>
            </CardContent>
            <AlertDialog open={confirming} onOpenChange={setConfirming}>
              <AlertDialogContent>
                <AlertDialogHeader>
                  <AlertDialogTitle>Cancel job #{j.job_id}?</AlertDialogTitle>
                  <AlertDialogDescription>
                    The page being fetched finishes; the remaining entries are marked cancelled. You can retry them later.
                  </AlertDialogDescription>
                </AlertDialogHeader>
                <AlertDialogFooter>
                  <AlertDialogCancel>Keep running</AlertDialogCancel>
                  <AlertDialogAction onClick={() => { setConfirming(false); cancel.mutate(); }}>Cancel job</AlertDialogAction>
                </AlertDialogFooter>
              </AlertDialogContent>
            </AlertDialog>
          </>
        )}
      </QueryState>
    </Card>
  );
}

/** Says what starting a batch will do before it is started: which site, how fast, roughly how long. */
function BatchEstimate({ count }: { count: number }) {
  const api = useApi();
  const info = useQuery({ queryKey: ["system"], queryFn: () => api.get<{ seconds_per_page: number }>("/system/info") });
  const seconds = info.data?.seconds_per_page ?? 1;
  const minutes = Math.max(1, Math.ceil((count * (seconds + 2)) / 60)); // +2 s per page for download and checks
  return (
    <p className="text-sm text-muted-foreground">
      Downloads the selected laws from <strong>lawphil.net</strong> only, one page at a time and at most one request every{" "}
      {seconds} s. One batch runs at a time; you can cancel it.
      {count > 0 && <> {count} {count === 1 ? "page" : "pages"}: about {minutes} min.</>}
    </p>
  );
}
