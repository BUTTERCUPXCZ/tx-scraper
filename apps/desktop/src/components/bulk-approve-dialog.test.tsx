import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";

import { ValidationPage } from "@/pages/validation";
import { fakeApi, page, renderPage } from "@/test/fake-api";
import { documentSummary } from "@/test/samples";

afterEach(() => localStorage.clear());

const clean = documentSummary();
const quarantined = documentSummary({ id: 4, identifier: "RA 3720", short_name: "Food, Drug, and Cosmetic Act",
  current_version_id: null, collection_state: "quarantined" });
const item = (version_id: number, identifier: string, reason: string | null = null, checks: string[] = []) =>
  ({ version_id, document_id: 1, identifier, short_name: null, raw_sha256: "ab", reason, checks });
const plan = { eligible: [item(11, "RA 10863")], excluded: [item(20, "RA 3720", "needs_attention", ["identity"])] };

function api() {
  return fakeApi({
    "GET /documents": page([clean, quarantined]),
    "POST /reviews/bulk/preview": plan,
    "POST /reviews/bulk": { approved: plan.eligible, excluded: plan.excluded },
  });
}

describe("bulk approval", () => {
  it("approves all passed laws across pages after showing eligible and excluded counts", async () => {
    const client = api();
    renderPage(<ValidationPage />, client);
    await userEvent.click(await screen.findByRole("button", { name: /Approve All Passed/ }));
    const dialog = await screen.findByRole("dialog");
    expect(client.post).toHaveBeenCalledWith("/reviews/bulk/preview", { scope: "all_passed" });
    expect(await within(dialog).findByText("Will be approved")).toBeInTheDocument();
    expect(within(dialog).getByText(/does not mark any law as legally verified/)).toBeInTheDocument();
    expect(within(dialog).getByText("Needs attention: a blocking check failed (identity)")).toBeInTheDocument();
    await userEvent.type(within(dialog).getByLabelText("Your name"), "M. Santos");
    await userEvent.click(within(dialog).getByRole("button", { name: "Approve 1" }));
    await waitFor(() => expect(client.post).toHaveBeenCalledWith("/reviews/bulk", { scope: "all_passed", reviewer_label: "M. Santos" }));
    expect(await within(dialog).findByText("Approved 1")).toBeInTheDocument();
    expect(within(dialog).getByText(/1 left for investigation. Legal status was not changed./)).toBeInTheDocument();
  });

  it("approves only the selected rows, and a law that needs attention cannot be selected", async () => {
    const client = api();
    renderPage(<ValidationPage />, client);
    const approveSelected = await screen.findByRole("button", { name: /Approve selected \(0\)/ });
    expect(approveSelected).toBeDisabled();
    expect(await screen.findByRole("checkbox", { name: "Select RA 3720" })).toHaveAttribute("aria-disabled", "true");
    await userEvent.click(screen.getByRole("checkbox", { name: "Select all on this page" }));
    await userEvent.click(screen.getByRole("button", { name: /Approve selected \(1\)/ }));
    await waitFor(() => expect(client.post).toHaveBeenCalledWith("/reviews/bulk/preview", { scope: "selected", version_ids: [11] }));
  });
});
