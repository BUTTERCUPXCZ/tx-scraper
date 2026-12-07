import { useEffect, useState, type ReactNode } from "react";
import { AlertCircleIcon, LoaderCircleIcon } from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import type { Connection } from "@/lib/api";
import { waitForBackend, type StatusSource } from "@/lib/backend";

type State = { kind: "starting" } | { kind: "ready"; connection: Connection } | { kind: "failed"; message: string };

/** Holds the app on a startup screen until the backend answers /health; shows the reason if it cannot start. */
export function StartupGate({ status, children }: { status: StatusSource; children: (c: Connection) => ReactNode }) {
  const [state, setState] = useState<State>({ kind: "starting" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let live = true;
    setState({ kind: "starting" });
    waitForBackend(status).then(
      (connection) => live && setState({ kind: "ready", connection }),
      (error: Error) => live && setState({ kind: "failed", message: error.message }),
    );
    return () => {
      live = false;
    };
  }, [status, attempt]);

  if (state.kind === "ready") return children(state.connection);
  return (
    <main className="flex min-h-svh items-center justify-center p-6">
      {state.kind === "starting" ? (
        <p role="status" className="flex items-center gap-2 text-muted-foreground">
          <LoaderCircleIcon className="size-4 animate-spin" aria-hidden />
          Starting the local backend…
        </p>
      ) : (
        <Alert variant="destructive" className="max-w-lg">
          <AlertCircleIcon aria-hidden />
          <AlertTitle>The backend could not start</AlertTitle>
          <AlertDescription>
            <p>{state.message}</p>
            <Button variant="outline" size="sm" className="mt-3" onClick={() => setAttempt((n) => n + 1)}>
              Try again
            </Button>
          </AlertDescription>
        </Alert>
      )}
    </main>
  );
}
