import type { ReactElement } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRootRoute, createRoute, createRouter, RouterProvider } from "@tanstack/react-router";
import { render } from "@testing-library/react";
import { vi } from "vitest";

import { ApiError, type ApiClient, type Query } from "@/lib/api";
import { ApiProvider } from "@/lib/api-context";

type Handler = (query: Query | undefined, body: unknown) => unknown;

/** An ApiClient answering "METHOD /path" from a table; a handler may throw an ApiError. Unknown routes fail loudly. */
export function fakeApi(routes: Record<string, Handler | unknown>) {
  const call = (method: string) =>
    vi.fn(async (path: string, arg?: unknown) => {
      const key = `${method} ${path}`;
      if (!(key in routes)) throw new Error(`unexpected request ${key}`);
      const route = routes[key];
      return typeof route === "function" ? (route as Handler)(method === "GET" ? (arg as Query) : undefined, arg) : route;
    });
  const api = { get: call("GET"), post: call("POST"), patch: call("PATCH") };
  return api as typeof api & ApiClient;
}

export function apiError(status: number, code: string, message: string, request_id = "req-1") {
  return () => {
    throw new ApiError(status, { code, message, request_id });
  };
}

/** Renders a page inside a router (pages use Link), a fresh query cache and the fake client. */
export function renderPage(page: ReactElement, api: ApiClient) {
  const root = createRootRoute();
  const route = createRoute({ getParentRoute: () => root, path: "/", component: () => page });
  const router = createRouter({ routeTree: root.addChildren([route]), history: createMemoryHistory() });
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <ApiProvider client={api}>
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    </ApiProvider>,
  );
}

export const page = <T,>(items: T[], total = items.length) => ({ items, total, limit: 50, offset: 0 });
