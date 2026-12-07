import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { LawText } from "@/components/law-text";
import { fakeApi, renderPage } from "@/test/fake-api";

const block = (ordinal: number, block_type: string, content: string, section_label: string | null = null) =>
  ({ ordinal, block_type, section_label, title_path: [], content });

describe("LawText", () => {
  it("shows every stored block, across pages, as plain text in order", async () => {
    const first = [
      block(1, "caption", "[ REPUBLIC ACT NO. 10863, May 30, 2016 ]"),
      block(2, "heading", "TITLE I\nPRELIMINARY PROVISIONS"),
      ...Array.from({ length: 198 }, (_, i) => block(i + 3, "section", `Section ${i + 100}. Text ${i}.`, `Section ${i + 100}`)),
    ];
    const second = [block(201, "section", "Section 999. <b>Last</b> — final words.", "Section 999")];
    const api = fakeApi({
      "GET /versions/11/sections": (q: { offset: number }) =>
        ({ items: q.offset === 0 ? first : second, total: 201, limit: 200, offset: q.offset }),
    });
    renderPage(<LawText versionId={11} />, api);
    expect(await screen.findByText("Section 999")).toBeInTheDocument();
    expect(api.get).toHaveBeenCalledWith("/versions/11/sections", { limit: 200, offset: 200 });
    expect(screen.getByText(/PRELIMINARY PROVISIONS/)).toBeInTheDocument();
    expect(screen.getByText("Section 100").tagName).toBe("STRONG"); // label emphasised, words unchanged
    expect(screen.getByText(/<b>Last<\/b> — final words\./)).toBeInTheDocument(); // markup stays text, never HTML
    expect(screen.getByRole("article", { name: "Law text" }).querySelectorAll("p")).toHaveLength(201);
  });
});
