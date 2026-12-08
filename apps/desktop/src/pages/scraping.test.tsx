import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { ScrapingPage } from "@/pages/scraping";
import { apiError, fakeApi, page, renderPage } from "@/test/fake-api";
import { entry, job } from "@/test/samples";

const entries = page([
  entry({ id: 1, identifier: "RA 10863", collection_state: "collected" }),
  entry({ id: 2, identifier: "RA 9280" }),
  entry({ id: 3, identifier: "RA 8293", collection_state: "failed" }),
]);

describe("Scraping", () => {
  it("starts a batch of the selected entries", async () => {
    const api = fakeApi({
      "GET /system/info": { seconds_per_page: 1 },
      "GET /registry": entries,
      "GET /scraping/jobs": page([]),
      "POST /scraping/jobs": { job_id: 7 },
      "GET /scraping/jobs/7": job({ status: "completed", done: 2, succeeded: 2, by_status: { collected: 2 } }),
      "GET /scraping/jobs/7/items": page([]),
    });
    renderPage(<ScrapingPage />, api);
    await userEvent.click(await screen.findByRole("button", { name: "Select not yet collected" }));
    expect(screen.getByText(/2 pages: about 1 min/)).toBeInTheDocument();
    expect(screen.getByText("lawphil.net")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Start batch \(2\)/ }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/scraping/jobs", { registry_ids: [2, 3] }));
    expect(await screen.findByText("Job #7")).toBeInTheDocument();
  });

  it("shows why a batch was refused", async () => {
    renderPage(<ScrapingPage />, fakeApi({
      "GET /registry": entries,
      "GET /scraping/jobs": page([]),
      "POST /scraping/jobs": apiError(409, "job_active", "job 5 is still running"),
    }));
    await userEvent.click(await screen.findByRole("button", { name: "Select all" }));
    await userEvent.click(screen.getByRole("button", { name: /Start batch \(3\)/ }));
    expect(await screen.findByText("job 5 is still running")).toBeInTheDocument();
  });

  it("polls a running job until it finishes and lists item problems", async () => {
    let polls = 0;
    renderPage(<ScrapingPage />, fakeApi({
      "GET /registry": entries,
      "GET /scraping/jobs": page([job()]),
      "GET /scraping/jobs/7": () =>
        ++polls < 2 ? job() : job({ status: "partial_failed", done: 2, succeeded: 1, by_status: { collected: 1, failed: 1 } }),
      "GET /scraping/jobs/7/items": page([
        { item_id: 1, registry_id: 2, identifier: "RA 9280", status: "failed", attempt_count: 3, version_id: null, error_code: "http_status", error_message: "404 from lawphil.net" },
      ]),
    }));
    expect(await screen.findByRole("button", { name: /Cancel/ })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: /Retry unfinished/ }, { timeout: 4000 })).toBeInTheDocument();
    expect(screen.getByText("http_status: 404 from lawphil.net")).toBeInTheDocument();
    expect(screen.getByText(/1 succeeded · 1 collected · 1 failed/)).toBeInTheDocument();
  });

  it("asks before cancelling", async () => {
    const api = fakeApi({
      "GET /registry": entries,
      "GET /scraping/jobs": page([job()]),
      "GET /scraping/jobs/7": job(),
      "GET /scraping/jobs/7/items": page([]),
      "POST /scraping/jobs/7/cancel": job({ cancel_requested: true }),
    });
    renderPage(<ScrapingPage />, api);
    await userEvent.click(await screen.findByRole("button", { name: /Cancel/ }));
    await userEvent.click(await screen.findByRole("button", { name: "Keep running" }));
    expect(api.post).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: /Cancel/ }));
    await userEvent.click(await screen.findByRole("button", { name: "Cancel job" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/scraping/jobs/7/cancel"));
  });

  it("says when an item was collected from the E-Library fallback", async () => {
    renderPage(<ScrapingPage />, fakeApi({
      "GET /registry": entries,
      "GET /scraping/jobs": page([job({ status: "completed", done: 2, succeeded: 2, by_status: { collected: 2 } })]),
      "GET /scraping/jobs/7": job({ status: "completed", done: 2, succeeded: 2, by_status: { collected: 2 } }),
      "GET /scraping/jobs/7/items": page([
        { item_id: 1, registry_id: 1, identifier: "RA 10863", status: "collected", attempt_count: 1, version_id: 5, source_key: "elibrary", error_code: null, error_message: null },
        { item_id: 2, registry_id: 2, identifier: "RA 9280", status: "collected", attempt_count: 1, version_id: 6, source_key: "lawphil", error_code: null, error_message: null },
      ]),
    }));
    // the item table, not the registry list above it, which names the same laws
    const badge = await screen.findByText("from E-Library");
    expect(badge.closest("tr")!).toHaveTextContent("RA 10863");
    expect(screen.getAllByText("from E-Library")).toHaveLength(1); // the Lawphil item has none
  });
});
