import { Badge } from "@/components/ui/badge";
import { label } from "@/lib/types";

/** The everyday name under an identifier, e.g. "Customs Modernization and Tariff Act (CMTA)". */
export function ShortName({ name }: { name: string | null }) {
  return name ? <span className="block text-xs font-normal text-muted-foreground">{name}</span> : null;
}

/** Which list a law belongs to, as in the collection plan: "P0 · Core customs laws". */
export function GroupBadge({ category, priority }: { category: string; priority: string }) {
  return <Badge variant="outline" className="whitespace-nowrap">{priority} · {label(category)}</Badge>;
}
