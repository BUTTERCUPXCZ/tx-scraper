import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { StartupGate } from "@/app/startup";

const connection = { base_url: "http://127.0.0.1:5123", token: "t".repeat(64), data_dir: "/data", data_dir_is_default: true };

describe("StartupGate", () => {
  it("shows the reason and retries when the backend cannot start", async () => {
    const status = vi
      .fn()
      .mockResolvedValueOnce({ connection: null, error: "could not start the backend: uv not found" })
      .mockResolvedValue({ connection, error: null });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("{}", { status: 200 })));
    render(<StartupGate status={status}>{(c) => <p>connected to {c.base_url}</p>}</StartupGate>);

    expect(screen.getByRole("status")).toHaveTextContent("Starting the local backend");
    expect(await screen.findByText("could not start the backend: uv not found")).toBeInTheDocument();
    expect(screen.queryByText(/connected/)).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("connected to http://127.0.0.1:5123")).toBeInTheDocument();
    vi.unstubAllGlobals();
  });
});
