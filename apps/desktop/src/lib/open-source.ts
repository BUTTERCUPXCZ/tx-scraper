import { invoke } from "@tauri-apps/api/core";

/** Opens a source page in the user's browser. The shell refuses anything but https://lawphil.net pages and
 * E-Library Republic Act pages (src-tauri/src/source_link.rs). */
export function openSource(url: string): Promise<void> {
  return invoke<void>("open_source", { url });
}

export function isLawphilUrl(url: string): boolean {
  try {
    const parsed = new URL(url);
    return parsed.protocol === "https:" && ["lawphil.net", "www.lawphil.net"].includes(parsed.hostname);
  } catch {
    return false;
  }
}

const ELIBRARY_ORIGIN = "https://elibrary.judiciary.gov.ph/";
const ELIBRARY_ACT_PATH = /^\/thebookshelf\/showdocs\/2\/[1-9][0-9]*$/;

/** Same rule as the shell's `is_elibrary_page`: the exact stored form of an E-Library Republic Act page. */
export function isElibraryUrl(url: string): boolean {
  if (!url.startsWith(ELIBRARY_ORIGIN)) return false;
  try {
    const parsed = new URL(url);
    return parsed.href === url && !parsed.search && !parsed.hash && ELIBRARY_ACT_PATH.test(parsed.pathname);
  } catch {
    return false;
  }
}
