import { useMemo } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";

import { TooltipProvider } from "@/components/ui/tooltip";
import { createApiClient, type Connection } from "@/lib/api";
import { ApiProvider, ConnectionProvider } from "@/lib/api-context";
import { tauriStatus } from "@/lib/backend";
import { StartupGate } from "@/app/startup";
import { createAppRouter } from "@/app/router";

function ConnectedApp({ connection }: { connection: Connection }) {
  const { router, queryClient, api } = useMemo(() => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } } });
    return { router: createAppRouter(), queryClient, api: createApiClient(connection) };
  }, [connection]);
  return (
    <ConnectionProvider connection={connection}>
    <ApiProvider client={api}>
      <QueryClientProvider client={queryClient}>
        <TooltipProvider>
          <RouterProvider router={router} />
        </TooltipProvider>
      </QueryClientProvider>
    </ApiProvider>
    </ConnectionProvider>
  );
}

export default function App() {
  return <StartupGate status={tauriStatus}>{(connection) => <ConnectedApp connection={connection} />}</StartupGate>;
}
