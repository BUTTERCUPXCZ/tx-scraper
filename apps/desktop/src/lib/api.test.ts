import { describe, expect, it, vi } from "vitest";

import { ApiError, createApiClient } from "@/lib/api";

const connection = { base_url: "http://127.0.0.1:5123", token: "t".repeat(64), data_dir: "/data", data_dir_is_default: true };

function respond(status: number, body: unknown) {
  return vi.fn(async () => new Response(JSON.stringify(body), { status }));
}

describe("api client", () => {
  it("sends the bearer token and drops empty query values", async () => {
    const fetcher = respond(200, { items: [] });
    await createApiClient(connection, fetcher).get("/registry", { q: "RA", enabled: false, category: "", limit: undefined });
    const [url, init] = fetcher.mock.calls[0] as unknown as [URL, RequestInit];
    expect(url.toString()).toBe("http://127.0.0.1:5123/api/v1/registry?q=RA&enabled=false");
    expect(init.headers).toEqual({ Authorization: `Bearer ${connection.token}` });
  });

  it("sends JSON bodies", async () => {
    const fetcher = respond(202, { job_id: 4 });
    const result = await createApiClient(connection, fetcher).post<{ job_id: number }>("/scraping/jobs", { registry_ids: [1] });
    const [, init] = fetcher.mock.calls[0] as unknown as [URL, RequestInit];
    expect(result.job_id).toBe(4);
    expect(init.method).toBe("POST");
    expect(init.body).toBe('{"registry_ids":[1]}');
    expect((init.headers as Record<string, string>)["Content-Type"]).toBe("application/json");
  });

  it("turns the error envelope into ApiError", async () => {
    const fetcher = respond(409, { code: "job_active", message: "a job is running", details: { job_id: 2 }, request_id: "r1" });
    const error = await createApiClient(connection, fetcher)
      .post("/scraping/jobs")
      .then(() => { throw new Error("expected a rejection"); }, (e: ApiError) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect([error.status, error.code, error.message, error.requestId]).toEqual([409, "job_active", "a job is running", "r1"]);
    expect(error.details).toEqual({ job_id: 2 });
  });

  it("reports a non-envelope error body and an unreachable backend", async () => {
    const plain = vi.fn(async () => new Response("oops", { status: 502 }));
    await expect(createApiClient(connection, plain).get("/x")).rejects.toMatchObject({ status: 502, code: "http_error" });
    const down = vi.fn(async () => {
      throw new TypeError("Failed to fetch");
    });
    await expect(createApiClient(connection, down).get("/x")).rejects.toMatchObject({ status: 0, code: "backend_unreachable" });
  });
});
