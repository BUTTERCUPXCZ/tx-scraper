import { invoke } from "@tauri-apps/api/core";

/** Opens a Lawphil page in the user's browser. The shell refuses anything but https://lawphil.net pages. */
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
