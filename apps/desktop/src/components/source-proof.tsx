import { useMutation, useQuery } from "@tanstack/react-query";
import { CircleAlertIcon, CircleCheckIcon, CircleMinusIcon, CircleXIcon, ExternalLinkIcon, ShieldCheckIcon, ShieldAlertIcon } from "lucide-react";

import { ErrorAlert, QueryState } from "@/components/query-state";
import { Button } from "@/components/ui/button";
import { useApi } from "@/lib/api-context";
import { describeCheck, type Verdict } from "@/lib/check-text";
import { isElibraryUrl, isLawphilUrl, openSource } from "@/lib/open-source";
import type { Validation, Version } from "@/lib/types";

const VERDICT = {
  passed: { icon: CircleCheckIcon, text: "Passed", className: "text-primary" },
  failed: { icon: CircleXIcon, text: "Failed", className: "text-destructive" },
  check_by_eye: { icon: CircleAlertIcon, text: "Check by eye", className: "text-amber-600 dark:text-amber-400" },
  not_checked: { icon: CircleMinusIcon, text: "Not checked", className: "text-muted-foreground" },
} satisfies Record<Verdict, unknown>;

/** "Is this real?": where the text came from, when, and what the automatic checks proved, in plain words. */
export function SourceProof({ version }: { version: Version }) {
  const api = useApi();
  const checks = useQuery({
    queryKey: ["validations", version.id],
    queryFn: () => api.get<Validation[]>(`/versions/${version.id}/validations`),
  });
  const open = useMutation({ mutationFn: () => openSource(version.source_url) });
  // The name comes from where collection says the page came from; the button only for an address of that same site.
  const fromElibrary = version.source_key === "elibrary";
  const site = fromElibrary ? "E-Library" : "Lawphil";
  const openable = fromElibrary ? isElibraryUrl(version.source_url) : isLawphilUrl(version.source_url);

  return (
    <section aria-labelledby={`source-${version.id}`} className="space-y-3 rounded-lg border p-4">
      <div className="flex flex-wrap items-start gap-3">
        <div className="min-w-0 flex-1 space-y-1">
          <h2 id={`source-${version.id}`} className="font-heading font-semibold">Where this came from</h2>
          <p className="text-sm">
            {fromElibrary ? "Downloaded from the Supreme Court E-Library" : openable ? "Downloaded from lawphil.net" : "Downloaded from"}{" "}
            on <time dateTime={version.fetched_at}>{new Date(version.fetched_at).toLocaleString()}</time>
          </p>
          {fromElibrary && (
            <p className="text-xs text-muted-foreground">
              Lawphil had no page for this law, so the E-Library address recorded for it was used instead.
            </p>
          )}
          <p className="font-mono text-xs break-all text-muted-foreground">{version.source_url}</p>
          <p className="text-xs text-muted-foreground" title={version.raw_sha256}>
            Page fingerprint (SHA-256): <span className="font-mono">{version.raw_sha256.slice(0, 16)}…</span>
          </p>
        </div>
        {openable && (
          <Button variant="outline" onClick={() => open.mutate()} disabled={open.isPending}>
            <ExternalLinkIcon aria-hidden /> Open on {site}
          </Button>
        )}
      </div>
      {open.isError && <ErrorAlert error={open.error} title="Could not open the page" />}
      <QueryState query={checks} rows={4}>
        {(rows) => {
          const sentences = rows.map(describeCheck);
          const verified = version.failed_checks.length === 0;
          const Shield = verified ? ShieldCheckIcon : ShieldAlertIcon;
          return (
            <>
              <p className={`flex items-center gap-2 text-sm font-medium ${verified ? "text-primary" : "text-destructive"}`}>
                <Shield className="size-4" aria-hidden />
                {verified
                  ? "Checked against the source page: every blocking check passed."
                  : "Does not match the source page: a blocking check failed. Do not rely on this text."}
              </p>
              <ul className="divide-y rounded-md border" aria-label="Automatic checks">
                {sentences.map((s) => {
                  const v = VERDICT[s.verdict];
                  return (
                    <li key={s.key} className="flex gap-3 p-2 text-sm">
                      <v.icon className={`mt-0.5 size-4 shrink-0 ${v.className}`} aria-hidden />
                      <div className="min-w-0">
                        <p>
                          <span className="font-medium">{s.title}</span>{" "}
                          <span className={`text-xs ${v.className}`}>· {v.text}</span>
                        </p>
                        <p className="text-muted-foreground">{s.detail}</p>
                      </div>
                    </li>
                  );
                })}
              </ul>
            </>
          );
        }}
      </QueryState>
    </section>
  );
}
