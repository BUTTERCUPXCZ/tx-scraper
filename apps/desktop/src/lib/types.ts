/** Response shapes of the local API (apps/backend/app/dto). Dates arrive as ISO strings. */

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export type CollectionState = "not_collected" | "collected" | "quarantined" | "failed";

export interface DashboardSummary {
  registry_total: number;
  enabled: number;
  by_state: Record<CollectionState, number>;
  approved: number;
  by_document_type: Record<string, number>;
  active_job_id: number | null;
}

export interface RegistryEntry {
  id: number;
  source_key: string;
  document_type: string;
  identifier: string;
  short_name: string | null;
  year: number;
  category: string;
  priority: string;
  target_url: string;
  /** Supreme Court E-Library page, used only when Lawphil answers not found (Acts only). */
  fallback_url: string | null;
  enabled: boolean;
  collection_state: CollectionState;
  document_id: number | null;
  current_version_id: number | null;
}

export interface RegistryLink {
  id: number;
  source_identifier: string;
  target_identifier: string;
  relationship: string;
  origin: string;
  verified: boolean;
  reviewer_label: string | null;
  reviewed_at: string | null;
}

export interface JobProgress {
  job_id: number;
  status: string;
  total: number;
  done: number;
  succeeded: number;
  by_status: Record<string, number>;
  cancel_requested: boolean;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface JobItem {
  item_id: number;
  registry_id: number;
  identifier: string;
  status: string;
  attempt_count: number;
  version_id: number | null;
  /** Source of that version: "lawphil", or "elibrary" when the fallback was used; null without a version. */
  source_key: string | null;
  error_code: string | null;
  error_message: string | null;
}

export interface DocumentSummary {
  id: number;
  registry_id: number;
  identifier: string;
  short_name: string | null;
  document_type: string;
  category: string;
  priority: string;
  title: string | null;
  current_version_id: number | null;
  /** Source of the current version (or the newest if none is current). */
  source_key: string | null;
  version_count: number;
  collection_state: CollectionState;
  review_status: ReviewStatus;
}

export interface Version {
  id: number;
  document_id: number;
  is_current: boolean;
  parser_version: string;
  source_key: string;
  source_url: string;
  fetched_at: string;
  issued_date: string | null;
  legal_status: string;
  legal_status_record: LegalStatusRecord | null;
  review_status: ReviewStatus;
  review: Review | null;
  content_hash: string;
  raw_sha256: string;
  section_count: number;
  failed_checks: string[];
}

export type ReviewStatus = "pending" | "approved" | "rejected";

export interface Review {
  decision: "approved" | "rejected";
  reviewer_label: string;
  reason: string | null;
  reviewed_at: string;
  method?: "single" | "bulk";
  raw_sha256?: string | null;
}

export interface LegalStatusRecord {
  status: string;
  evidence: string;
  evidence_url: string | null;
  reviewer_label: string;
  recorded_at: string;
}

export interface ReviewHistory {
  reviews: Review[];
  legal_status: LegalStatusRecord[];
}

export interface Section {
  ordinal: number;
  block_type: string;
  section_label: string | null;
  title_path: string[];
  content: string;
}

export interface Validation {
  check_key: string;
  outcome: string;
  severity: string;
  evidence: Record<string, unknown>;
  validator_version: string;
  checked_at: string;
}

export interface RawPreview {
  sha256: string;
  content_type: string;
  byte_size: number;
  total_characters: number;
  start: number;
  text: string;
}

// Closed vocabularies (apps/backend/app/models/vocabulary.py).
export const DOCUMENT_TYPES = ["republic_act", "decision"] as const;
export const CATEGORIES = [
  "core_customs", "trade_taxation", "agri_import_export", "regulated_commodities", "export_ecozones",
] as const;
export const PRIORITIES = ["P0", "P1", "P2"] as const;
export const REVIEW_STATUSES = ["pending", "approved", "rejected"] as const;
export const LEGAL_STATUSES = ["unknown", "active", "amended", "superseded", "repealed", "suspended", "draft"] as const;
export const ACTIVE_JOB_STATUSES = ["queued", "running"];

export interface ExportFile {
  name: string;
  bytes: number;
  sha256: string;
}

export interface ExportManifest {
  export_id: string;
  format: string;
  record_counts: { documents: number; records: number; links: number };
  /** Sources used (schema 1.2); absent in exports made before it. */
  sources?: string[];
  files: ExportFile[];
  legal_status_warning: string;
}

export interface ExportView {
  export_id: string;
  status: "running" | "completed" | "failed";
  format: string;
  version_ids: number[];
  created_at: string;
  completed_at: string | null;
  error: string | null;
  relative_path: string | null;
  manifest: ExportManifest | null;
}

export const EXPORT_FORMATS = ["jsonl", "json", "markdown"] as const;

// Words people use, not internal codes. The codes stay in the API and exports.
const LABELS: Record<string, string> = {
  republic_act: "Republic Act", jsonl: "JSONL", json: "JSON", quarantined: "Needs attention", partial_failed: "Some failed",
  pending: "Not reviewed", not_checked: "Not checked", not_collected: "Not collected", warn: "Check by eye",
  core_customs: "Core customs laws", trade_taxation: "Trade regulations and taxation",
  agri_import_export: "Agricultural importation and exportation",
  regulated_commodities: "Regulated commodities and product compliance", export_ecozones: "Export development and economic zones",
};

/** One-sentence meaning of each state, shown as help text next to badges and in legends. */
export const STATE_HELP: Record<string, string> = {
  not_collected: "Not downloaded from lawphil.net yet.",
  collected: "Downloaded from lawphil.net and every automatic check passed.",
  quarantined: "Downloaded, but an automatic check failed (for example the page is a different law). Kept for inspection; cannot be approved or exported.",
  failed: "The last download attempt failed (for example the page was not found). Try again from Scraping.",
  pending: "Nobody has reviewed this version yet.",
  approved: "A reviewer confirmed the text matches the source page. Not a legal certification.",
  rejected: "A reviewer found a problem; it cannot be exported.",
};

export function label(value: string): string {
  if (value in LABELS) return LABELS[value];
  return value.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
}
