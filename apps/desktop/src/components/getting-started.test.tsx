import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { DataFolder } from "@/components/data-folder";
import { DashboardPage } from "@/pages/dashboard";
import { ConnectionProvider } from "@/lib/api-context";
import { fakeApi, page, renderPage } from "@/test/fake-api";

const empty = {
  registry_total: 0, enabled: 0, approved: 0, by_document_type: {}, active_job_id: null,
  by_state: { collected: 0, quarantined: 0, failed: 0, not_collected: 0 },
};

describe("first run", () => {
  it("loads the 37 Acts from the dashboard's getting-started guide", async () => {
    let loaded = false;
    const api = fakeApi({
      "GET /dashboard/summary": () => (loaded ? { ...empty, registry_total: 37, enabled: 37, by_state: { ...empty.by_state, not_collected: 37 } } : empty),
      "GET /scraping/jobs": page([]),
      "POST /registry/seed": () => { loaded = true; return { sources_added: 1, entries_added: 37, entries_kept: 0, links_added: 16, links_kept: 0 }; },
    });
    renderPage(<DashboardPage />, api);
    expect(await screen.findByText("1. Load the list of laws")).toBeInTheDocument();
    expect(screen.getByText(/Stays on this computer; nothing is downloaded/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Load the 37 Acts/ }));
    expect(await screen.findByRole("status")).toHaveTextContent("Loaded 37 laws and 16 amendment links.");
    await waitFor(() => expect(screen.queryByRole("button", { name: /Load the 37 Acts/ })).not.toBeInTheDocument());
    expect(screen.getByRole("link", { name: "Go to Scraping" })).toBeInTheDocument();
  });
});

describe("DataFolder", () => {
  const connection = { base_url: "http://127.0.0.1:1", token: "t", data_dir: "/home/me/.local/share/app", data_dir_is_default: true };

  it("labels the normal folder as the user's data", () => {
    render(<ConnectionProvider connection={connection}><DataFolder /></ConnectionProvider>);
    expect(screen.getByText("Your data")).toBeInTheDocument();
    expect(screen.getByText("/home/me/.local/share/app")).toBeInTheDocument();
  });

  it("flags any other folder as demo or test data", () => {
    render(<ConnectionProvider connection={{ ...connection, data_dir: "/tmp/demo/app", data_dir_is_default: false }}><DataFolder /></ConnectionProvider>);
    expect(screen.getByText("Other data folder (demo or test)")).toBeInTheDocument();
  });
});
