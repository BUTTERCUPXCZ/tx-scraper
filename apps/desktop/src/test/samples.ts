import type { DocumentSummary, JobProgress, RegistryEntry, Version } from "@/lib/types";

export function entry(over: Partial<RegistryEntry> = {}): RegistryEntry {
  return {
    id: 1, source_key: "lawphil", document_type: "republic_act", identifier: "RA 10863", short_name: "Customs Modernization and Tariff Act (CMTA)", year: 2016,
    category: "core_customs", priority: "P0", target_url: "https://lawphil.net/statutes/repacts/ra2016/ra_10863_2016.html",
    enabled: true, collection_state: "not_collected", document_id: null, current_version_id: null, fallback_url: null, ...over,
  };
}

export function job(over: Partial<JobProgress> = {}): JobProgress {
  return {
    job_id: 7, status: "running", total: 2, done: 0, succeeded: 0, by_status: { queued: 2 }, cancel_requested: false,
    created_at: "2026-12-06T10:00:00Z", started_at: null, finished_at: null, ...over,
  };
}

export function documentSummary(over: Partial<DocumentSummary> = {}): DocumentSummary {
  return {
    id: 3, registry_id: 1, identifier: "RA 10863", short_name: "Customs Modernization and Tariff Act (CMTA)", document_type: "republic_act",
    category: "core_customs", priority: "P0",
    title: "Customs Modernization and Tariff Act", current_version_id: 11, source_key: "lawphil", version_count: 1, collection_state: "collected", review_status: "pending", ...over,
  };
}

export function version(over: Partial<Version> = {}): Version {
  return {
    id: 11, document_id: 3, is_current: true, parser_version: "lawphil-statute/1", source_key: "lawphil", source_url: "https://lawphil.net/x.html",
    fetched_at: "2026-12-06T10:00:00Z", issued_date: null, legal_status: "unknown", content_hash: "c".repeat(64),
    raw_sha256: "a".repeat(64), section_count: 2, failed_checks: [], legal_status_record: null,
    review_status: "pending", review: null, ...over,
  };
}
