/** Startup handshake with the Tauri shell: ask for the backend's address and token, then poll /health until the
 * backend has migrated, recovered and is serving (docs/02). */
import { invoke } from "@tauri-apps/api/core";

import type { Connection } from "@/lib/api";

export interface BackendStatus {
  connection: Connection | null;
  error: string | null;
}

export type StatusSource = () => Promise<BackendStatus>;

export const tauriStatus: StatusSource = () => invoke<BackendStatus>("backend_status");

export async function waitForBackend(
  status: StatusSource,
  { timeoutMs = 60_000, intervalMs = 250, fetcher = fetch as typeof fetch, now = Date.now } = {},
): Promise<Connection> {
  const deadline = now() + timeoutMs;
  for (;;) {
    const current = await status();
    if (current.error) throw new Error(current.error);
    if (current.connection) {
      const healthy = await fetcher(new URL("/api/v1/health", current.connection.base_url))
        .then((r) => r.ok)
        .catch(() => false);
      if (healthy) return current.connection;
    }
    if (now() >= deadline) throw new Error("The backend did not become ready in time.");
    await new Promise((resolve) => setTimeout(resolve, intervalMs));
  }
}
