import { describe, expect, it, vi } from "vitest";

import { waitForBackend } from "@/lib/backend";

const connection = { base_url: "http://127.0.0.1:5123", token: "t".repeat(64), data_dir: "/data", data_dir_is_default: true };

describe("waitForBackend", () => {
  it("returns the connection once /health answers", async () => {
    const fetcher = vi
      .fn()
      .mockRejectedValueOnce(new TypeError("refused"))
      .mockResolvedValueOnce(new Response("{}", { status: 200 }));
    const result = await waitForBackend(async () => ({ connection, error: null }), { intervalMs: 1, fetcher });
    expect(result).toEqual(connection);
    expect(fetcher).toHaveBeenCalledTimes(2);
    expect(String(fetcher.mock.calls[0][0])).toBe("http://127.0.0.1:5123/api/v1/health");
  });

  it("stops with the shell's error when the backend exits", async () => {
    const status = vi
      .fn()
      .mockResolvedValueOnce({ connection, error: null })
      .mockResolvedValueOnce({ connection: null, error: "the backend exited (exit status: 1)" });
    const fetcher = vi.fn().mockRejectedValue(new TypeError("refused"));
    await expect(waitForBackend(status, { intervalMs: 1, fetcher })).rejects.toThrow("the backend exited");
  });

  it("gives up after the timeout", async () => {
    let clock = 0;
    const fetcher = vi.fn().mockResolvedValue(new Response("{}", { status: 503 }));
    const wait = waitForBackend(async () => ({ connection, error: null }), {
      timeoutMs: 100, intervalMs: 1, fetcher, now: () => (clock += 30),
    });
    await expect(wait).rejects.toThrow("did not become ready");
  });
});
