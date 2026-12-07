import { invoke } from "@tauri-apps/api/core";

/** Opens the native folder picker and copies the finished export there. Resolves to the folder written, or null when
 * the user cancels. The shell builds the source path from the ID; the webview never handles paths. */
export function saveExport(exportId: string): Promise<string | null> {
  return invoke<string | null>("save_export", { exportId });
}
