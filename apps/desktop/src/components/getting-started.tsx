import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { CircleCheckIcon, CircleIcon, ListPlusIcon } from "lucide-react";

import { ErrorAlert } from "@/components/query-state";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useApi } from "@/lib/api-context";
import type { DashboardSummary } from "@/lib/types";

interface SeedResult {
  entries_added: number;
  entries_kept: number;
  links_added: number;
}

/** The four steps from an empty app to an export, each marked done from the live counts. */
export function GettingStarted({ summary }: { summary: DashboardSummary }) {
  const api = useApi();
  const queryClient = useQueryClient();
  const seed = useMutation({
    mutationFn: () => api.post<SeedResult>("/registry/seed"),
    onSuccess: () => queryClient.invalidateQueries(),
  });
  const steps = [
    {
      done: summary.registry_total > 0,
      title: "Load the list of laws",
      text: "Adds the 37 customs-related Republic Acts and their amendment links. Stays on this computer; nothing is downloaded.",
      action: summary.registry_total === 0 && (
        <Button size="sm" onClick={() => seed.mutate()} disabled={seed.isPending}>
          <ListPlusIcon aria-hidden /> Load the 37 Acts
        </Button>
      ),
    },
    {
      done: summary.by_state.collected > 0,
      title: "Download them from lawphil.net",
      text: "Pick laws on the Scraping page and start a batch. Each page is checked against itself automatically.",
      action: summary.registry_total > 0 && <Link to="/scraping" className="text-sm underline">Go to Scraping</Link>,
    },
    {
      done: summary.approved > 0,
      title: "Review what was downloaded",
      text: "Compare the text with the Lawphil page, then approve or reject it.",
      action: summary.by_state.collected > 0 && <Link to="/validation" className="text-sm underline">Go to Validation</Link>,
    },
    {
      done: false,
      title: "Export approved laws",
      text: "Write JSONL, JSON or Markdown files with a manifest you can verify.",
      action: summary.approved > 0 && <Link to="/exports" className="text-sm underline">Go to Exports</Link>,
    },
  ];
  return (
    <Card>
      <CardHeader>
        <CardTitle>Getting started</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <ol className="space-y-3">
          {steps.map((step, i) => {
            const Icon = step.done ? CircleCheckIcon : CircleIcon;
            return (
              <li key={step.title} className="flex gap-3">
                <Icon className={`mt-0.5 size-5 shrink-0 ${step.done ? "text-primary" : "text-muted-foreground"}`} aria-hidden />
                <div className="min-w-0 flex-1 space-y-1">
                  <p className="font-medium">
                    {i + 1}. {step.title}
                    <span className="sr-only">{step.done ? " (done)" : " (to do)"}</span>
                  </p>
                  <p className="text-sm text-muted-foreground">{step.text}</p>
                  {step.action}
                </div>
              </li>
            );
          })}
        </ol>
        {seed.isError && <ErrorAlert error={seed.error} title="The list was not loaded" />}
        {seed.isSuccess && (
          <p role="status" className="text-sm">
            Loaded {seed.data.entries_added} laws and {seed.data.links_added} amendment links.
          </p>
        )}
      </CardContent>
    </Card>
  );
}
