import type { ReactNode } from "react";
import type { UseQueryResult } from "@tanstack/react-query";
import { AlertCircleIcon, UnplugIcon } from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api";

/** One way to show an API failure: the backend's message, its code and request id for the log. */
export function ErrorAlert({ error, title = "Request failed" }: { error: unknown; title?: string }) {
  const api = error instanceof ApiError ? error : null;
  const unreachable = api?.code === "backend_unreachable";
  return (
    <Alert variant="destructive">
      {unreachable ? <UnplugIcon aria-hidden /> : <AlertCircleIcon aria-hidden />}
      <AlertTitle>{unreachable ? "Disconnected from the local backend" : title}</AlertTitle>
      <AlertDescription>
        <p>{error instanceof Error ? error.message : String(error)}</p>
        {api && !unreachable && (
          <p className="text-xs">
            {api.code}
            {api.requestId && ` · request ${api.requestId}`}
          </p>
        )}
      </AlertDescription>
    </Alert>
  );
}

/** Loading skeleton, error alert, or the data. */
export function QueryState<T>({
  query, children, rows = 3,
}: { query: UseQueryResult<T>; children: (data: T) => ReactNode; rows?: number }) {
  if (query.isPending) {
    return (
      <div className="space-y-2" aria-busy="true" aria-label="Loading">
        {Array.from({ length: rows }, (_, i) => <Skeleton key={i} className="h-8 w-full" />)}
      </div>
    );
  }
  if (query.isError) return <ErrorAlert error={query.error} />;
  return <>{children(query.data)}</>;
}

export function EmptyState({ children }: { children: ReactNode }) {
  return <p className="rounded-lg border border-dashed p-6 text-center text-sm text-muted-foreground">{children}</p>;
}
