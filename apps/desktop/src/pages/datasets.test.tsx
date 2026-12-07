import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { DatasetsPage } from "@/pages/datasets";
import { fakeApi, page, renderPage } from "@/test/fake-api";
import { documentSummary, version } from "@/test/samples";

const sections = page([
  { ordinal: 1, block_type: "caption", section_label: null, title_path: [], content: "REPUBLIC ACT NO. 10863" },
  { ordinal: 2, block_type: "section", section_label: "SECTION 1.", title_path: ["CHAPTER 1"], content: "Short Title.\n– This Act shall be known as…" },
]);

describe("Datasets", () => {
  it("opens a document's current version with ordered sections and checks", async () => {
    const api = fakeApi({
      "GET /documents": page([documentSummary()]),
      "GET /documents/3/versions": [version()],
      "GET /versions/11/sections": sections,
      "GET /versions/11/validations": [
        { check_key: "fidelity", outcome: "pass", severity: "quarantine", evidence: { ratio: 1 }, validator_version: "tx-validate/1", checked_at: "2026-12-06T10:00:00Z" },
      ],
    });
    renderPage(<DatasetsPage />, api);
    await userEvent.click(await screen.findByRole("button", { name: "RA 10863" }));
    expect(await screen.findByText("SECTION 1.")).toBeInTheDocument();
    expect(screen.getByText(/This Act shall be known as/)).toHaveClass("whitespace-pre-wrap");
    expect(screen.getByText("CHAPTER 1")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "Check details" }));
    expect(await screen.findByText("fidelity")).toBeInTheDocument();
  });

  it("shows a quarantined document's newest version with the failed checks", async () => {
    renderPage(<DatasetsPage />, fakeApi({
      "GET /documents": page([documentSummary({ collection_state: "quarantined", current_version_id: null })]),
      "GET /documents/3/versions": [version({ id: 12, is_current: false, failed_checks: ["identity"] })],
      "GET /versions/12/sections": page([]),
      "GET /versions/12/validations": [],
    }));
    await userEvent.click(await screen.findByRole("button", { name: "RA 10863" }));
    expect(await screen.findByText("failed: identity")).toBeInTheDocument();
    expect(screen.queryByText("Current")).not.toBeInTheDocument();
  });

  it("shows the raw page source as text, never as markup", async () => {
    const hostile = '<script>window.pwned = true</script><img src=x onerror="window.pwned = true"><b>bold</b>';
    const api = fakeApi({
      "GET /documents": page([documentSummary()]),
      "GET /documents/3/versions": [version()],
      "GET /versions/11/sections": sections,
      "GET /versions/11/validations": [],
      "GET /versions/11/raw": { sha256: "a".repeat(64), content_type: "text/html", byte_size: 90, total_characters: hostile.length, start: 0, text: hostile },
    });
    const { container } = renderPage(<DatasetsPage />, api);
    await userEvent.click(await screen.findByRole("button", { name: "RA 10863" }));
    await userEvent.click(await screen.findByRole("tab", { name: "Raw source" }));
    const raw = await screen.findByTestId("raw-text");
    expect(raw.textContent).toBe(hostile);
    expect(raw.children).toHaveLength(0);
    expect(container.querySelector("script, img, b")).toBeNull();
    expect((window as unknown as { pwned?: boolean }).pwned).toBeUndefined();
    await waitFor(() => expect(api.get).toHaveBeenCalledWith("/versions/11/raw", { start: 0, length: 20_000 }));
  });

  it("searches documents by text", async () => {
    const api = fakeApi({ "GET /documents": page([]) });
    renderPage(<DatasetsPage />, api);
    expect(await screen.findByText(/No collected documents match/)).toBeInTheDocument();
    await userEvent.type(screen.getByRole("textbox", { name: "Search documents" }), "tariff");
    await waitFor(() => expect(api.get).toHaveBeenLastCalledWith("/documents", expect.objectContaining({ q: "tariff", offset: 0 })));
  });
});
