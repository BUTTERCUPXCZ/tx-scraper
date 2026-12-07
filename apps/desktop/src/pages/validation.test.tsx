import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";

import { ValidationPage, ValidationReviewPage } from "@/pages/validation";
import { apiError, fakeApi, page, renderPage } from "@/test/fake-api";
import { documentSummary, version } from "@/test/samples";

const passing = [{ check_key: "fidelity", outcome: "pass", severity: "quarantine", evidence: { ratio: 1 }, validator_version: "tx-validate/1", checked_at: "2026-12-06T10:00:00Z" }];
const empty = { reviews: [], legal_status: [] };

function routes(extra: Record<string, unknown> = {}) {
  return {
    "GET /documents": page([documentSummary()]),
    "GET /documents/3": documentSummary(),
    "GET /documents/3/versions": [version()],
    "GET /versions/11/validations": passing,
    "GET /versions/11/sections": page([]),
    "GET /versions/11/reviews": empty,
    ...extra,
  };
}

async function open() {
  await screen.findByText("Version 11");
}

afterEach(() => localStorage.clear());

describe("Validation", () => {
  it("lists documents awaiting review and approves one, remembering the reviewer's name", async () => {
    const api = fakeApi(routes({ "POST /versions/11/review": version({ review_status: "approved" }) }));
    const list = renderPage(<ValidationPage />, api);
    expect(await screen.findByRole("link", { name: "RA 10863" })).toHaveAttribute("href", "/validation/3");
    expect(screen.getByText("Customs Modernization and Tariff Act (CMTA)")).toBeInTheDocument(); // which law, at a glance
    expect(screen.getByText("P0 · Core customs laws")).toBeInTheDocument();
    expect(api.get).toHaveBeenCalledWith("/documents", { review_status: "pending", limit: 25, offset: 0 });
    expect(screen.getByText("not a legal certification", { exact: false })).toBeInTheDocument();
    list.unmount();
    renderPage(<ValidationReviewPage documentId={3} />, api);
    await open();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("RA 10863 · Customs Modernization and Tariff Act (CMTA)");
    expect(screen.getByText("P0 · Core customs laws")).toBeInTheDocument();
    expect(await screen.findByText("fidelity")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /Approve/ }));
    const dialog = await screen.findByRole("dialog");
    await userEvent.type(within(dialog).getByLabelText("Your name"), "M. Santos");
    await userEvent.click(within(dialog).getByRole("button", { name: "Approve" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/versions/11/review", {
      decision: "approved", reviewer_label: "M. Santos", reason: undefined,
    }));
    expect(localStorage.getItem("txds.reviewerName")).toBe("M. Santos");
  });

  it("shows why the backend refused an approval", async () => {
    localStorage.setItem("txds.reviewerName", "M. Santos");
    renderPage(<ValidationReviewPage documentId={3} />, fakeApi(routes({
      "POST /versions/11/review": apiError(400, "reason_required", "explain how these checks were reviewed before approving"),
    })));
    await open();
    await userEvent.click(screen.getByRole("button", { name: /Approve/ }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByLabelText("Your name")).toHaveValue("M. Santos");
    await userEvent.click(within(dialog).getByRole("button", { name: "Approve" }));
    expect(await within(dialog).findByText("explain how these checks were reviewed before approving")).toBeInTheDocument();
  });

  it("does not offer approval for a quarantined version but allows rejecting it with a reason", async () => {
    localStorage.setItem("txds.reviewerName", "M. Santos");
    const api = fakeApi(routes({
      "GET /documents/3/versions": [version({ is_current: false, failed_checks: ["identity"] })],
      "POST /versions/11/review": version({ review_status: "rejected" }),
    }));
    renderPage(<ValidationReviewPage documentId={3} />, api);
    await open();
    expect(screen.getByRole("button", { name: /Approve/ })).toBeDisabled();
    expect(screen.getByText("failed: identity")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Reject/ }));
    const dialog = await screen.findByRole("dialog");
    await userEvent.type(within(dialog).getByLabelText("Reason"), "page is another G.R. number");
    await userEvent.click(within(dialog).getByRole("button", { name: "Reject" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/versions/11/review", {
      decision: "rejected", reviewer_label: "M. Santos", reason: "page is another G.R. number",
    }));
  });

  it("records legal status with evidence", async () => {
    localStorage.setItem("txds.reviewerName", "M. Santos");
    const api = fakeApi(routes({ "POST /versions/11/legal-status": version({ legal_status: "repealed" }) }));
    renderPage(<ValidationReviewPage documentId={3} />, api);
    await open();
    await userEvent.click(screen.getByRole("button", { name: /Legal status/ }));
    const dialog = await screen.findByRole("dialog");
    await userEvent.click(within(dialog).getByRole("combobox", { name: "Legal status" }));
    await userEvent.click(await screen.findByRole("option", { name: "Repealed" }));
    await userEvent.type(within(dialog).getByLabelText("Evidence"), "Repealed by RA 99999 section 2");
    await userEvent.type(within(dialog).getByLabelText(/Evidence link/), "https://www.officialgazette.gov.ph/x");
    await userEvent.click(within(dialog).getByRole("button", { name: "Record" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/versions/11/legal-status", {
      status: "repealed", evidence: "Repealed by RA 99999 section 2",
      evidence_url: "https://www.officialgazette.gov.ph/x", reviewer_label: "M. Santos",
    }));
  });

  it("shows review history with evidence links as plain text", async () => {
    const history = {
      reviews: [{ decision: "rejected", reviewer_label: "M. Santos", reason: "Section 3 cut", reviewed_at: "2026-12-06T10:00:00Z" }],
      legal_status: [{ status: "amended", evidence: "Amended by RA 12345", evidence_url: "https://example.gov.ph/ra12345",
        reviewer_label: "M. Santos", recorded_at: "2026-12-06T11:00:00Z" }],
    };
    const { container } = renderPage(<ValidationReviewPage documentId={3} />, fakeApi(routes({ "GET /versions/11/reviews": history })));
    await open();
    expect(await screen.findByText("Section 3 cut")).toBeInTheDocument();
    expect(screen.getByText("https://example.gov.ph/ra12345")).toBeInTheDocument();
    expect(container.querySelector("a[href^='https://example']")).toBeNull();
  });
});
