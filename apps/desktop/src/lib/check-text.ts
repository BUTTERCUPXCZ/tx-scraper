import type { Validation } from "@/lib/types";

export type Verdict = "passed" | "failed" | "check_by_eye" | "not_checked";

export interface CheckSentence {
  key: string;
  verdict: Verdict;
  title: string;
  detail: string;
}

const TITLES: Record<string, string> = {
  layout: "Page layout recognised",
  identity: "Right law",
  extraction: "Legal text extracted",
  coverage: "Every section present",
  fidelity: "Text matches the page",
  metadata: "Title and date",
  integrity: "Saved copy unchanged",
  decision_structure: "Decision parts found",
};

const n = (value: unknown) => (typeof value === "number" ? value.toLocaleString() : String(value ?? "?"));
const list = (value: unknown) => (Array.isArray(value) && value.length ? value.join(", ") : "nothing");

/** Turns one stored check result into a sentence a non-programmer can act on. Unknown checks still show, plainly. */
export function describeCheck(check: Validation): CheckSentence {
  const e = check.evidence as Record<string, unknown>;
  const verdict: Verdict = check.outcome === "pass" ? "passed" : check.outcome === "fail" ? "failed"
    : check.outcome === "warn" ? "check_by_eye" : "not_checked";
  const title = TITLES[check.check_key] ?? check.check_key;
  const say = (detail: string): CheckSentence => ({ key: check.check_key, verdict, title, detail });

  if (verdict === "not_checked") return say(`Not checked automatically${e.reason ? `: ${e.reason}` : ""}. Compare with the page yourself.`);
  switch (check.check_key) {
    case "identity":
      return verdict === "passed"
        ? say(`The page names ${e.expected}, the law that was asked for.`)
        : say(`Expected ${e.expected}, but the page names ${list(e.observed)}.`);
    case "coverage":
      if (verdict === "passed") return say(`All ${n(e.sections)} sections were found, checked by a second, independent count.`);
      if (verdict === "check_by_eye" && Array.isArray(e.quoted_sections)) return say(quotedSections(e.sections, e.quoted_sections as [number, number][]));
      if (verdict === "check_by_eye") return say(`${n(e.sections)} sections found, but the numbering skips (${list(e.gaps_within_run)}). Check those places on the page.`);
      return say(`Section count differs: ${n(e.parsed)} extracted, ${n(e.independent)} on the page.`);
    case "fidelity":
      return verdict === "passed"
        ? say(`The stored text is identical to the page's text (${n(e.characters)} characters).`)
        : say(`The stored text differs from the page at character ${n(e.first_difference_at)}.`);
    case "integrity":
      return verdict === "passed"
        ? say("The downloaded page file still has the same fingerprint (SHA-256) as when it was saved.")
        : say("The saved page file changed after download.");
    case "extraction":
      return verdict === "passed" ? say(`${n(e.blocks)} blocks of legal text extracted.`) : say("No legal text was found on the page.");
    case "layout":
      return verdict === "passed" ? say("The page has a layout this app knows how to read.") : say(`The page layout is unfamiliar${e.reason ? `: ${e.reason}` : ""}.`);
    case "metadata":
      return verdict === "passed" ? say("The title and date were found.") : say(`Missing: ${list(e.missing)}.`);
    case "decision_structure":
      return verdict === "passed" ? say(`A ${e.doc_type} with its ruling was found.`) : say("The ruling or the decision type was not found.");
    default:
      return say(verdict === "passed" ? "Passed." : "Did not pass.");
  }
}

/** Amending Acts quote the sections they insert into another law; say where, so the reviewer can look. */
function quotedSections(sections: unknown, quoted: [number, number][]): string {
  const byHost = new Map<number, number[]>();
  for (const [host, n] of quoted) byHost.set(host, [...(byHost.get(host) ?? []), n]);
  const where = [...byHost].map(([host, ns]) => {
    const shown = ns.length > 3 ? `${ns[0]}–${ns[ns.length - 1]}` : ns.join(", ");
    return `Section${ns.length === 1 ? "" : "s"} ${shown} inside Section ${host}`;
  });
  return `All ${n(sections)} sections found. The page also quotes ${where.join("; ")}: text this Act puts into another law, `
    + "stored as part of the section that quotes it. Check those places on the page.";
}
