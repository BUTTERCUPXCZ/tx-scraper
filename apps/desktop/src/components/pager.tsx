import { Button } from "@/components/ui/button";

export function Pager({
  total, limit, offset, onOffset,
}: { total: number; limit: number; offset: number; onOffset: (offset: number) => void }) {
  if (total <= limit) return null;
  const last = Math.min(offset + limit, total);
  return (
    <nav aria-label="Pagination" className="flex items-center justify-end gap-2 text-sm text-muted-foreground">
      <span>
        {offset + 1}–{last} of {total}
      </span>
      <Button variant="outline" size="sm" disabled={offset === 0} onClick={() => onOffset(Math.max(0, offset - limit))}>
        Previous
      </Button>
      <Button variant="outline" size="sm" disabled={last >= total} onClick={() => onOffset(offset + limit)}>
        Next
      </Button>
    </nav>
  );
}
