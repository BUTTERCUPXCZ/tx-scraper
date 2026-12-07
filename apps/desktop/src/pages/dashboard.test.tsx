import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { DashboardPage } from "@/pages/dashboard";
import { apiError, fakeApi, page, renderPage } from "@/test/fake-api";
import { job } from "@/test/samples";

const summary = {
  registry_total: 38, enabled: 37, by_state: { collected: 30, quarantined: 2, failed: 1, not_collected: 4 }, approved: 12,
  by_document_type: { republic_act: 37 }, active_job_id: 7,
};

describe("Dashboard", () => {
  it("shows coverage counts and recent jobs", async () => {
    renderPage(<DashboardPage />, fakeApi({
      "GET /dashboard/summary": summary,
      "GET /scraping/jobs": page([job({ status: "partial_failed", done: 2, succeeded: 1 })]),
    }));
    expect(await screen.findByText("37 of 38 registry entries enabled · 37 Republic Acts", { exact: false })).toBeInTheDocument();
    expect(screen.getByText("job #7 running")).toBeInTheDocument();
    expect(screen.getByText("Needs attention").closest("[data-slot=card]")).toHaveTextContent("2");
    expect(screen.getByText("Approved").closest("[data-slot=card]")).toHaveTextContent("12");
    expect(screen.getByText("Some failed")).toBeInTheDocument();
  });

  it("shows the backend's error with its code and request id, and an empty job list", async () => {
    renderPage(<DashboardPage />, fakeApi({
      "GET /dashboard/summary": apiError(500, "internal_error", "unexpected error; see the backend log", "r-42"),
      "GET /scraping/jobs": page([]),
    }));
    expect(await screen.findByText("unexpected error; see the backend log")).toBeInTheDocument();
    expect(screen.getByText("internal_error · request r-42")).toBeInTheDocument();
    expect(screen.getByText(/No jobs yet/)).toBeInTheDocument();
  });

  it("says when the backend is unreachable", async () => {
    renderPage(<DashboardPage />, fakeApi({
      "GET /dashboard/summary": apiError(0, "backend_unreachable", "The local backend is not responding."),
      "GET /scraping/jobs": page([]),
    }));
    expect(await screen.findByText("Disconnected from the local backend")).toBeInTheDocument();
  });
});
