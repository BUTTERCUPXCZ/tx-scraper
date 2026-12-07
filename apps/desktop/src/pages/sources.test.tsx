import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { SourcesPage } from "@/pages/sources";
import { apiError, fakeApi, page, renderPage } from "@/test/fake-api";
import { entry } from "@/test/samples";

describe("Sources", () => {
  it("lists entries with their state and toggles enabled through PATCH", async () => {
    const api = fakeApi({
      "GET /registry": page([entry({ collection_state: "quarantined" })]),
      "GET /registry/links": [],
      "PATCH /registry/1": entry({ enabled: false }),
    });
    renderPage(<SourcesPage />, api);
    const row = (await screen.findByText("RA 10863")).closest("tr")!;
    expect(within(row).getByText("Needs attention")).toBeInTheDocument();
    await userEvent.click(within(row).getByRole("switch", { name: "Enable RA 10863" }));
    await waitFor(() => expect(api.patch).toHaveBeenCalledWith("/registry/1", { enabled: false }));
  });

  it("passes the search text to the API", async () => {
    const api = fakeApi({ "GET /registry": page([]), "GET /registry/links": [] });
    renderPage(<SourcesPage />, api);
    expect(await screen.findByText(/No laws match/)).toBeInTheDocument();
    await userEvent.type(screen.getByRole("textbox", { name: "Search identifier" }), "9280");
    await waitFor(() => expect(api.get).toHaveBeenLastCalledWith("/registry", expect.objectContaining({ q: "9280", offset: 0 })));
  });

  it("adds an entry and shows the backend's validation message when refused", async () => {
    let attempts = 0;
    const api = fakeApi({
      "GET /registry": page([]),
      "GET /registry/links": [],
      "POST /registry": (_q: unknown, body: unknown) => {
        attempts += 1;
        if (attempts === 1) apiError(400, "invalid_registry_entry", "the URL names RA 9281, not RA 9280")();
        return { ...entry(), ...(body as object) };
      },
    });
    renderPage(<SourcesPage />, api);
    await userEvent.click(await screen.findByRole("button", { name: /Add entry/ }));
    await userEvent.type(screen.getByLabelText("Identifier"), "RA 9280");
    await userEvent.type(screen.getByLabelText("Year"), "2004");
    await userEvent.type(screen.getByLabelText("Lawphil URL"), "https://lawphil.net/statutes/repacts/ra2004/ra_9281_2004.html");
    await userEvent.click(screen.getByRole("button", { name: "Add" }));

    expect(await screen.findByText("the URL names RA 9281, not RA 9280")).toBeInTheDocument();
    expect(api.post).toHaveBeenCalledWith("/registry", {
      document_type: "republic_act", identifier: "RA 9280", year: 2004, category: "core_customs", priority: "P1",
      target_url: "https://lawphil.net/statutes/repacts/ra2004/ra_9281_2004.html",
    });
    await userEvent.click(screen.getByRole("button", { name: "Add" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("lists amendment links and verifies one with the reviewer's name", async () => {
    localStorage.setItem("txds.reviewerName", "M. Santos");
    const link = { id: 1, source_identifier: "RA 10863", target_identifier: "RA 1937", relationship: "repeals", origin: "seed",
      verified: false, reviewer_label: null, reviewed_at: null };
    const api = fakeApi({
      "GET /registry": page([entry()]),
      "GET /registry/links": [link],
      "POST /registry/links/1/verify": { ...link, verified: true, reviewer_label: "M. Santos" },
    });
    renderPage(<SourcesPage />, api);
    await userEvent.click(await screen.findByRole("tab", { name: "Amendment links" }));
    expect(await screen.findByText("RA 1937")).toBeInTheDocument();
    expect(screen.getByText("Repeals")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Verify RA 10863 repeals RA 1937" }));
    expect(screen.getByLabelText("Your name")).toHaveValue("M. Santos");
    await userEvent.click(screen.getByRole("button", { name: "Verify" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/registry/links/1/verify", { reviewer_label: "M. Santos" }));
    localStorage.clear();
  });
});
