import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ExportsPage } from "@/pages/exports";
import { apiError, fakeApi, page, renderPage } from "@/test/fake-api";
import { documentSummary } from "@/test/samples";
import type { ExportView } from "@/lib/types";

const invoke = vi.hoisted(() => vi.fn());
vi.mock("@tauri-apps/api/core", () => ({ invoke }));

const ID = "0123456789abcdef0123456789abcdef";
const approved = page([
  documentSummary({ id: 3, identifier: "RA 10863", current_version_id: 11, review_status: "approved" }),
  documentSummary({ id: 4, identifier: "G.R. No. 180046", current_version_id: 12, review_status: "approved" }),
]);

function done(over: Partial<ExportView> = {}): ExportView {
  return {
    export_id: ID, status: "completed", format: "jsonl", version_ids: [11, 12], created_at: "2026-12-06T10:00:00Z",
    completed_at: "2026-12-06T10:00:01Z", error: null, relative_path: `exports/${ID}`,
    manifest: {
      export_id: ID, format: "jsonl", record_counts: { documents: 2, records: 420, links: 1 },
      files: [{ name: "records.jsonl", bytes: 1000, sha256: "f".repeat(64) }, { name: "links.json", bytes: 90, sha256: "e".repeat(64) }],
      legal_status_warning: "review_status 'approved' … not a legal certification.",
    },
    ...over,
  };
}

beforeEach(() => invoke.mockReset());

describe("Exports", () => {
  it("exports the selected approved versions in the chosen format", async () => {
    const api = fakeApi({
      "GET /documents": approved,
      "GET /exports": page([]),
      "POST /exports": { export_id: ID },
    });
    renderPage(<ExportsPage />, api);
    await userEvent.click(await screen.findByRole("button", { name: "Select all" }));
    expect(api.get).toHaveBeenCalledWith("/documents", { review_status: "approved", limit: 200 });
    await userEvent.click(screen.getByRole("combobox", { name: "Format" }));
    await userEvent.click(await screen.findByRole("option", { name: "Markdown" }));
    await userEvent.click(screen.getByRole("button", { name: /Export \(2\)/ }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/exports", { version_ids: [11, 12], format: "markdown" }));
  });

  it("lists why versions were refused", async () => {
    const refuse = () => {
      const error = apiError(409, "export_not_allowed", "only approved versions that pass every blocking check can be exported");
      try { error(); } catch (e) { Object.assign((e as { details: object }).details, { versions: [{ version_id: 12, reason: "not_approved" }] }); throw e; }
    };
    renderPage(<ExportsPage />, fakeApi({ "GET /documents": approved, "GET /exports": page([]), "POST /exports": refuse }));
    await userEvent.click(await screen.findByRole("button", { name: "Select all" }));
    await userEvent.click(screen.getByRole("button", { name: /Export \(2\)/ }));
    expect(await screen.findByText("Version 12: not approved")).toBeInTheDocument();
  });

  it("shows the manifest and saves the export through the shell's folder picker", async () => {
    invoke.mockResolvedValue("/home/me/Exports/tx-dataset-export-0123");
    renderPage(<ExportsPage />, fakeApi({ "GET /documents": approved, "GET /exports": page([done()]) }));
    await userEvent.click(await screen.findByRole("button", { name: "Details" }));
    expect(screen.getByText("records.jsonl")).toBeInTheDocument();
    expect(screen.getByText("f".repeat(64))).toBeInTheDocument();
    expect(screen.getByText(/2 documents · 420 records · 1 links/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Save to folder/ }));
    expect(invoke).toHaveBeenCalledWith("save_export", { exportId: ID });
    expect(await screen.findByRole("status")).toHaveTextContent("Saved to /home/me/Exports/tx-dataset-export-0123");
  });

  it("says nothing when the picker is cancelled and shows a shell error", async () => {
    invoke.mockResolvedValueOnce(null).mockRejectedValueOnce(new Error("/home/me/x already exists"));
    renderPage(<ExportsPage />, fakeApi({ "GET /documents": approved, "GET /exports": page([done()]) }));
    await userEvent.click(await screen.findByRole("button", { name: "Details" }));
    await userEvent.click(screen.getByRole("button", { name: /Save to folder/ }));
    await waitFor(() => expect(invoke).toHaveBeenCalledTimes(1));
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Save to folder/ }));
    expect(await screen.findByText("/home/me/x already exists")).toBeInTheDocument();
  });

  it("polls a running export and shows a failure's reason", async () => {
    let calls = 0;
    renderPage(<ExportsPage />, fakeApi({
      "GET /documents": page([]),
      "GET /exports": () => page([++calls < 2 ? done({ status: "running", manifest: null })
        : done({ status: "failed", manifest: null, relative_path: null, error: "unexpected error while writing; see the backend log" })]),
    }));
    expect(await screen.findByText(/No approved documents yet/)).toBeInTheDocument();
    expect(await screen.findByText("unexpected error while writing; see the backend log", {}, { timeout: 3000 })).toBeInTheDocument();
    const row = screen.getByText("Failed").closest("tr")!;
    expect(within(row).queryByRole("button", { name: "Details" })).not.toBeInTheDocument();
  });
});
