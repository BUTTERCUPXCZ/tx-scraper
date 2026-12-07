import { Badge } from "@/components/ui/badge";
import { STATE_HELP, label } from "@/lib/types";

const VARIANT: Record<string, "default" | "secondary" | "destructive" | "outline"> = {
  collected: "default",
  approved: "default",
  rejected: "destructive",
  pending: "outline",
  unchanged: "default",
  completed: "default",
  pass: "default",
  quarantined: "destructive",
  failed: "destructive",
  fail: "destructive",
  partial_failed: "destructive",
  interrupted: "destructive",
  running: "secondary",
  queued: "secondary",
  warn: "secondary",
};

/** Collection, job, item and check states share one look. Unknown values render plainly, never hidden. */
export function StatusBadge({ status }: { status: string }) {
  return <Badge variant={VARIANT[status] ?? "outline"} title={STATE_HELP[status]}>{label(status)}</Badge>;
}
