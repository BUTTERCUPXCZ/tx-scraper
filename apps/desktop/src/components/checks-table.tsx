import { useQuery } from "@tanstack/react-query";

import { EmptyState, QueryState } from "@/components/query-state";
import { StatusBadge } from "@/components/status-badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useApi } from "@/lib/api-context";
import type { Validation } from "@/lib/types";

/** Check results of one version with their evidence (docs/08). Shared by Datasets and Validation. */
export function ChecksTable({ versionId }: { versionId: number }) {
  const api = useApi();
  const checks = useQuery({
    queryKey: ["validations", versionId],
    queryFn: () => api.get<Validation[]>(`/versions/${versionId}/validations`),
  });
  return (
    <QueryState query={checks}>
      {(rows) =>
        rows.length === 0 ? (
          <EmptyState>No checks recorded.</EmptyState>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Check</TableHead>
                <TableHead>Outcome</TableHead>
                <TableHead>If failed</TableHead>
                <TableHead>Evidence</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((c) => (
                <TableRow key={c.check_key}>
                  <TableCell className="font-medium">{c.check_key}</TableCell>
                  <TableCell><StatusBadge status={c.outcome} /></TableCell>
                  <TableCell>{c.severity}</TableCell>
                  <TableCell className="max-w-xl">
                    <code className="block text-xs break-all whitespace-pre-wrap">{JSON.stringify(c.evidence)}</code>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )
      }
    </QueryState>
  );
}

