import { FolderIcon, FlaskConicalIcon } from "lucide-react";

import { useConnection } from "@/lib/api-context";

/** Which folder this window reads and writes, so demo or test data is never taken for the user's own. */
export function DataFolder() {
  const connection = useConnection();
  if (!connection) return null;
  const mine = connection.data_dir_is_default;
  const Icon = mine ? FolderIcon : FlaskConicalIcon;
  return (
    <div className={`space-y-1 rounded-md border p-2 text-xs ${mine ? "" : "border-destructive/50 bg-destructive/5"}`}>
      <p className={`flex items-center gap-1.5 font-medium ${mine ? "" : "text-destructive"}`}>
        <Icon className="size-3.5" aria-hidden />
        {mine ? "Your data" : "Other data folder (demo or test)"}
      </p>
      <p className="font-mono break-all text-muted-foreground" title={connection.data_dir}>{connection.data_dir}</p>
    </div>
  );
}
