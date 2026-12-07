import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";

import { GettingStarted } from "@/components/getting-started";
import { EmptyState, QueryState } from "@/components/query-state";
import { StatusBadge } from "@/components/status-badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useApi } from "@/lib/api-context";
import { label, type DashboardSummary, type JobProgress, type Page } from "@/lib/types";

const TILES = [
  { key: "collected", hint: "downloaded from lawphil.net; every automatic check passed" },
  { key: "approved", hint: "current version approved by a reviewer" },
  { key: "quarantined", hint: "downloaded, but an automatic check failed" },
  { key: "failed", hint: "last fetch failed" },
  { key: "not_collected", hint: "never collected" },
] as const;

export function DashboardPage() {
  const api = useApi();
  const summary = useQuery({ queryKey: ["summary"], queryFn: () => api.get<DashboardSummary>("/dashboard/summary") });
  const jobs = useQuery({
    queryKey: ["jobs", { limit: 5, offset: 0 }],
    queryFn: () => api.get<Page<JobProgress>>("/scraping/jobs", { limit: 5 }),
  });

  return (
    <div className="space-y-6">
      <h1 className="font-heading text-2xl font-semibold">Dashboard</h1>
      <QueryState query={summary} rows={2}>
        {(s) => (
          <>
            {s.approved === 0 && <GettingStarted summary={s} />}
            <p className="text-sm text-muted-foreground">
              {s.enabled} of {s.registry_total} registry entries enabled
              {Object.entries(s.by_document_type).map(([type, n]) => ` · ${n} ${label(type)}${n === 1 ? "" : "s"}`).join("")}
              {s.active_job_id !== null && (
                <>
                  {" · "}
                  <Link to="/scraping" className="underline">job #{s.active_job_id} running</Link>
                </>
              )}
            </p>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-5">
              {TILES.map(({ key, hint }) => (
                <Card key={key}>
                  <CardHeader>
                    <CardDescription>{label(key)}</CardDescription>
                    <CardTitle className="text-3xl tabular-nums">{key === "approved" ? s.approved : s.by_state[key]}</CardTitle>
                  </CardHeader>
                  <CardContent className="text-xs text-muted-foreground">{hint}</CardContent>
                </Card>
              ))}
            </div>
          </>
        )}
      </QueryState>

      <section className="space-y-2">
        <h2 className="font-heading text-lg font-semibold">Recent jobs</h2>
        <QueryState query={jobs}>
          {(page) =>
            page.items.length === 0 ? (
              <EmptyState>No jobs yet. Start one from Scraping.</EmptyState>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Job</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead className="text-right">Succeeded</TableHead>
                    <TableHead className="text-right">Done / total</TableHead>
                    <TableHead>Created</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {page.items.map((job) => (
                    <TableRow key={job.job_id}>
                      <TableCell>#{job.job_id}</TableCell>
                      <TableCell><StatusBadge status={job.status} /></TableCell>
                      <TableCell className="text-right tabular-nums">{job.succeeded}</TableCell>
                      <TableCell className="text-right tabular-nums">{job.done} / {job.total}</TableCell>
                      <TableCell>{new Date(job.created_at).toLocaleString()}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )
          }
        </QueryState>
      </section>
    </div>
  );
}
