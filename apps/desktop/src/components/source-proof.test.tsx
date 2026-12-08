import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { SourceProof } from "@/components/source-proof";
import { fakeApi, renderPage } from "@/test/fake-api";
import { version } from "@/test/samples";

const invoke = vi.hoisted(() => vi.fn());
vi.mock("@tauri-apps/api/core", () => ({ invoke }));
beforeEach(() => invoke.mockReset());

const url = "https://lawphil.net/statutes/repacts/ra2016/ra_10863_2016.html";
const passing = [
  { check_key: "identity", outcome: "pass", severity: "quarantine", evidence: { expected: "RA 10863", observed: ["RA 10863"] }, validator_version: "v", checked_at: "2026-12-06T10:00:00Z" },
  { check_key: "fidelity", outcome: "pass", severity: "quarantine", evidence: { characters: 1000 }, validator_version: "v", checked_at: "2026-12-06T10:00:00Z" },
];

describe("SourceProof", () => {
  it("says where the text came from and what the checks proved, and opens the Lawphil page", async () => {
    invoke.mockResolvedValue(undefined);
    renderPage(<SourceProof version={version({ source_url: url })} />, fakeApi({ "GET /versions/11/validations": passing }));
    expect(await screen.findByText("Checked against the source page: every blocking check passed.")).toBeInTheDocument();
    expect(screen.getByText(/Downloaded from lawphil.net on/)).toBeInTheDocument();
    expect(screen.getByText("The page names RA 10863, the law that was asked for.")).toBeInTheDocument();
    expect(screen.getAllByText("· Passed")).toHaveLength(2); // verdict in words, not colour alone
    await userEvent.click(screen.getByRole("button", { name: /Open on Lawphil/ }));
    expect(invoke).toHaveBeenCalledWith("open_source", { url });
  });

  it("warns plainly when a blocking check failed", async () => {
    renderPage(<SourceProof version={version({ source_url: url, failed_checks: ["identity"] })} />, fakeApi({
      "GET /versions/11/validations": [{ ...passing[0], outcome: "fail", evidence: { expected: "RA 3720", observed: ["RA 6969"] } }],
    }));
    expect(await screen.findByText(/Does not match the source page/)).toBeInTheDocument();
    expect(screen.getByText("Expected RA 3720, but the page names RA 6969.")).toBeInTheDocument();
    expect(screen.getByText("· Failed")).toBeInTheDocument();
  });

  it("offers no browser button for an address that is not lawphil.net", async () => {
    renderPage(<SourceProof version={version({ source_url: "https://lawphil.net.evil.example/x.html" })} />,
      fakeApi({ "GET /versions/11/validations": passing }));
    await screen.findByText(/every blocking check passed/);
    expect(screen.queryByRole("button", { name: /Open on Lawphil/ })).not.toBeInTheDocument();
    await waitFor(() => expect(invoke).not.toHaveBeenCalled());
  });

  describe("E-Library fallback", () => {
    const elibrary = "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68014";

    it("names the E-Library and opens the address actually used", async () => {
      invoke.mockResolvedValue(undefined);
      renderPage(<SourceProof version={version({ source_key: "elibrary", source_url: elibrary })} />,
        fakeApi({ "GET /versions/11/validations": passing }));
      await screen.findByText(/every blocking check passed/);
      expect(screen.getByText(/Downloaded from the Supreme Court E-Library on/)).toBeInTheDocument();
      expect(screen.getByText(/Lawphil had no page for this law/)).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: /Open on Lawphil/ })).not.toBeInTheDocument();
      await userEvent.click(screen.getByRole("button", { name: /Open on E-Library/ }));
      expect(invoke).toHaveBeenCalledWith("open_source", { url: elibrary });
    });

    it("offers no browser button for an E-Library address outside the allowed pages", async () => {
      renderPage(<SourceProof version={version({ source_key: "elibrary", source_url: "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/1/68014" })} />,
        fakeApi({ "GET /versions/11/validations": passing }));
      await screen.findByText(/every blocking check passed/);
      expect(screen.getByText(/Downloaded from the Supreme Court E-Library on/)).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: /Open on/ })).not.toBeInTheDocument();
    });

    it("never offers to open a Lawphil-looking address under the E-Library's name", async () => {
      renderPage(<SourceProof version={version({ source_key: "elibrary", source_url: url })} />,
        fakeApi({ "GET /versions/11/validations": passing }));
      await screen.findByText(/every blocking check passed/);
      expect(screen.queryByRole("button", { name: /Open on/ })).not.toBeInTheDocument();
    });
  });
});
