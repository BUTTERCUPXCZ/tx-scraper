import { describe, expect, it } from "vitest";

import { describeCheck } from "@/lib/check-text";
import type { Validation } from "@/lib/types";

const check = (check_key: string, outcome: string, evidence: Record<string, unknown> = {}): Validation => ({
  check_key, outcome, severity: "quarantine", evidence, validator_version: "tx-validate/1", checked_at: "2026-12-06T10:00:00Z",
});

describe("describeCheck", () => {
  it.each([
    [check("identity", "pass", { expected: "RA 10863", observed: ["RA 10863"] }), "passed", "The page names RA 10863, the law that was asked for."],
    [check("identity", "fail", { expected: "G.R. No. 173931", observed: ["G.R. No. 180046"] }), "failed", "Expected G.R. No. 173931, but the page names G.R. No. 180046."],
    [check("coverage", "pass", { sections: 315 }), "passed", "All 315 sections were found, checked by a second, independent count."],
    [check("coverage", "warn", { sections: 34, gaps_within_run: ["5→7"] }), "check_by_eye", "34 sections found, but the numbering skips (5→7). Check those places on the page."],
    [check("coverage", "warn", { sections: 9, quoted_sections: [[2, 6]] }), "check_by_eye", "All 9 sections found. The page also quotes Section 6 inside Section 2: text this Act puts into another law, stored as part of the section that quotes it. Check those places on the page."],
    [check("coverage", "warn", { sections: 24, quoted_sections: [[17, 86], [17, 87], [17, 88], [17, 89], [18, 130]] }), "check_by_eye", "All 24 sections found. The page also quotes Sections 86–89 inside Section 17; Section 130 inside Section 18: text this Act puts into another law, stored as part of the section that quotes it. Check those places on the page."],
    [check("coverage", "fail", { parsed: 240, independent: 241 }), "failed", "Section count differs: 240 extracted, 241 on the page."],
    [check("fidelity", "pass", { characters: 412345 }), "passed", "The stored text is identical to the page's text (412,345 characters)."],
    [check("fidelity", "fail", { first_difference_at: 1200 }), "failed", "The stored text differs from the page at character 1,200."],
    [check("fidelity", "not_checked", { reason: "no independent comparison yet" }), "not_checked", "Not checked automatically: no independent comparison yet. Compare with the page yourself."],
    [check("integrity", "fail"), "failed", "The saved page file changed after download."],
    [check("metadata", "warn", { missing: ["issued_date"] }), "check_by_eye", "Missing: issued_date."],
    [check("brand_new_check", "pass"), "passed", "Passed."],
  ])("%#: %s", (input, verdict, detail) => {
    expect(describeCheck(input)).toMatchObject({ verdict, detail });
  });
});
