import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PlusIcon } from "lucide-react";

import { FilterSelect } from "@/components/filter-select";
import { Pager } from "@/components/pager";
import { EmptyState, ErrorAlert, QueryState } from "@/components/query-state";
import { GroupBadge, ShortName } from "@/components/law-label";
import { StatusBadge } from "@/components/status-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { STATE_HELP } from "@/lib/types";
import { useApi } from "@/lib/api-context";
import { useReviewerName } from "@/lib/reviewer";
import {
  CATEGORIES, DOCUMENT_TYPES, PRIORITIES, label, type Page, type RegistryEntry, type RegistryLink,
} from "@/lib/types";

const LIMIT = 50;

interface Filters {
  document_type?: string;
  category?: string;
  priority?: string;
  q?: string;
}

export function SourcesPage() {
  const api = useApi();
  const [filters, setFilters] = useState<Filters>({});
  const [offset, setOffset] = useState(0);
  const [editing, setEditing] = useState<RegistryEntry | "new" | null>(null);
  const [verifying, setVerifying] = useState<RegistryLink | null>(null);
  const update = (change: Filters) => {
    setFilters((f) => ({ ...f, ...change }));
    setOffset(0);
  };

  const registry = useQuery({
    queryKey: ["registry", filters, offset],
    queryFn: () => api.get<Page<RegistryEntry>>("/registry", { ...filters, limit: LIMIT, offset }),
  });
  const links = useQuery({ queryKey: ["links"], queryFn: () => api.get<RegistryLink[]>("/registry/links") });

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="font-heading text-2xl font-semibold">Sources</h1>
        <Button onClick={() => setEditing("new")}>
          <PlusIcon aria-hidden /> Add entry
        </Button>
      </div>
      <p className="text-sm text-muted-foreground">
        Registry of Lawphil pages to collect. An Act missing from Lawphil can also have a Supreme Court E-Library
        address, used only when Lawphil answers that the page does not exist.
      </p>
      <Tabs defaultValue="registry">
        <TabsList>
          <TabsTrigger value="registry">Registry</TabsTrigger>
          <TabsTrigger value="links">Amendment links</TabsTrigger>
        </TabsList>
        <TabsContent value="registry" className="space-y-3">
          <div className="flex flex-wrap gap-2">
            <Input
              aria-label="Search identifier"
              placeholder="Search identifier…"
              className="w-56"
              value={filters.q ?? ""}
              onChange={(e) => update({ q: e.target.value || undefined })}
            />
            <FilterSelect name="Document type" values={DOCUMENT_TYPES} value={filters.document_type} onChange={(v) => update({ document_type: v })} />
            <FilterSelect name="Category" values={CATEGORIES} value={filters.category} onChange={(v) => update({ category: v })} />
            <FilterSelect name="Priority" values={PRIORITIES} value={filters.priority} onChange={(v) => update({ priority: v })} />
          </div>
          <details className="rounded-md border p-3 text-sm">
            <summary className="cursor-pointer font-medium">What the states mean</summary>
            <dl className="mt-2 grid gap-x-4 gap-y-1 sm:grid-cols-[auto_1fr]">
              {(["not_collected", "collected", "quarantined", "failed"] as const).map((state) => (
                <div key={state} className="contents">
                  <dt><StatusBadge status={state} /></dt>
                  <dd className="text-muted-foreground">{STATE_HELP[state]}</dd>
                </div>
              ))}
            </dl>
          </details>
          <QueryState query={registry} rows={8}>
            {(page) =>
              page.items.length === 0 ? (
                <EmptyState>No laws match. If the list is empty, load it from the Dashboard.</EmptyState>
              ) : (
                <>
                  <RegistryTable entries={page.items} onEdit={setEditing} />
                  <Pager total={page.total} limit={LIMIT} offset={offset} onOffset={setOffset} />
                </>
              )
            }
          </QueryState>
        </TabsContent>
        <TabsContent value="links">
          <QueryState query={links}>
            {(rows) =>
              rows.length === 0 ? (
                <EmptyState>No amendment links.</EmptyState>
              ) : (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Act</TableHead>
                      <TableHead>Relationship</TableHead>
                      <TableHead>Target</TableHead>
                      <TableHead>Origin</TableHead>
                      <TableHead>Verified</TableHead>
                      <TableHead><span className="sr-only">Actions</span></TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {rows.map((l) => (
                      <TableRow key={l.id}>
                        <TableCell>{l.source_identifier}</TableCell>
                        <TableCell>{label(l.relationship)}</TableCell>
                        <TableCell>{l.target_identifier}</TableCell>
                        <TableCell>{label(l.origin)}</TableCell>
                        <TableCell>{l.verified ? `Yes, by ${l.reviewer_label}` : "No"}</TableCell>
                        <TableCell>
                          {!l.verified && (
                            <Button variant="ghost" size="sm" onClick={() => setVerifying(l)}
                              aria-label={`Verify ${l.source_identifier} ${l.relationship} ${l.target_identifier}`}>
                              Verify
                            </Button>
                          )}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              )
            }
          </QueryState>
        </TabsContent>
      </Tabs>
      {editing && <EntryDialog entry={editing === "new" ? null : editing} onClose={() => setEditing(null)} />}
      {verifying && <VerifyLinkDialog link={verifying} onClose={() => setVerifying(null)} />}
    </div>
  );
}

function RegistryTable({ entries, onEdit }: { entries: RegistryEntry[]; onEdit: (e: RegistryEntry) => void }) {
  const api = useApi();
  const queryClient = useQueryClient();
  const toggle = useMutation({
    mutationFn: (e: RegistryEntry) => api.patch<RegistryEntry>(`/registry/${e.id}`, { enabled: !e.enabled }),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["registry"] }),
  });
  return (
    <>
      {toggle.isError && <ErrorAlert error={toggle.error} title="Could not change the entry" />}
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Identifier</TableHead>
            <TableHead>Type</TableHead>
            <TableHead>Year</TableHead>
            <TableHead>Group</TableHead>
            <TableHead>State</TableHead>
            <TableHead>Enabled</TableHead>
            <TableHead><span className="sr-only">Actions</span></TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {entries.map((e) => (
            <TableRow key={e.id}>
              <TableCell className="font-medium">
                {e.identifier}
                {e.fallback_url && (
                  <Badge variant="outline" className="ml-2" title={e.fallback_url}>E-Library fallback</Badge>
                )}
                <ShortName name={e.short_name} />
              </TableCell>
              <TableCell>{label(e.document_type)}</TableCell>
              <TableCell className="tabular-nums">{e.year}</TableCell>
              <TableCell><GroupBadge category={e.category} priority={e.priority} /></TableCell>
              <TableCell><StatusBadge status={e.collection_state} /></TableCell>
              <TableCell>
                <Switch
                  aria-label={`Enable ${e.identifier}`}
                  checked={e.enabled}
                  disabled={toggle.isPending}
                  onCheckedChange={() => toggle.mutate(e)}
                />
              </TableCell>
              <TableCell>
                <Button variant="ghost" size="sm" onClick={() => onEdit(e)} aria-label={`Edit ${e.identifier}`}>
                  Edit
                </Button>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </>
  );
}

/** Add a new entry, or edit an existing one's target URL, priority and, for an Act, its E-Library fallback address
 * (identity never changes, docs/07). An empty fallback field clears the address. */
function EntryDialog({ entry, onClose }: { entry: RegistryEntry | null; onClose: () => void }) {
  const api = useApi();
  const queryClient = useQueryClient();
  const [form, setForm] = useState({
    document_type: entry?.document_type ?? "republic_act",
    identifier: entry?.identifier ?? "",
    year: entry ? String(entry.year) : "",
    category: entry?.category ?? "core_customs",
    priority: entry?.priority ?? "P1",
    target_url: entry?.target_url ?? "",
    fallback_url: entry?.fallback_url ?? "",
  });
  const hasFallback = entry?.document_type === "republic_act";
  const save = useMutation({
    mutationFn: () =>
      entry
        ? api.patch<RegistryEntry>(`/registry/${entry.id}`, {
            target_url: form.target_url,
            priority: form.priority,
            ...(hasFallback && { fallback_url: form.fallback_url.trim() || null }),
          })
        : api.post<RegistryEntry>("/registry", {
            document_type: form.document_type, identifier: form.identifier, year: Number(form.year),
            category: form.category, priority: form.priority, target_url: form.target_url,
          }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["registry"] });
      queryClient.invalidateQueries({ queryKey: ["summary"] });
      onClose();
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate();
  };
  const set = (key: keyof typeof form) => (value: string | undefined) => setForm((f) => ({ ...f, [key]: value ?? "" }));

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <form onSubmit={submit} className="space-y-4">
          <DialogHeader>
            <DialogTitle>{entry ? `Edit ${entry.identifier}` : "Add registry entry"}</DialogTitle>
            <DialogDescription>
              The URL must be an https lawphil.net page for the same Act or G.R. number and year.
            </DialogDescription>
          </DialogHeader>
          {!entry && (
            <>
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <Label>Document type</Label>
                  <FilterSelect name="Document type" values={DOCUMENT_TYPES} value={form.document_type} onChange={set("document_type")} allowAll={false} />
                </div>
                <div className="space-y-1">
                  <Label>Category</Label>
                  <FilterSelect name="Category" values={CATEGORIES} value={form.category} onChange={set("category")} allowAll={false} />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <Label htmlFor="identifier">Identifier</Label>
                  <Input id="identifier" required placeholder="RA 9280 or G.R. No. 123456" value={form.identifier} onChange={(e) => set("identifier")(e.target.value)} />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="year">Year</Label>
                  <Input id="year" required inputMode="numeric" pattern="[0-9]{4}" value={form.year} onChange={(e) => set("year")(e.target.value)} />
                </div>
              </div>
            </>
          )}
          <div className="space-y-1">
            <Label>Priority</Label>
            <FilterSelect name="Priority" values={PRIORITIES} value={form.priority} onChange={set("priority")} allowAll={false} />
          </div>
          <div className="space-y-1">
            <Label htmlFor="target_url">Lawphil URL</Label>
            <Input id="target_url" required type="url" value={form.target_url} onChange={(e) => set("target_url")(e.target.value)} />
          </div>
          {hasFallback && (
            <div className="space-y-1">
              <Label htmlFor="fallback_url">E-Library address (optional)</Label>
              <Input
                id="fallback_url"
                type="url"
                placeholder="https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/…"
                aria-describedby="fallback_url-help"
                value={form.fallback_url}
                onChange={(e) => set("fallback_url")(e.target.value)}
              />
              <p id="fallback_url-help" className="text-xs text-muted-foreground">
                Used only when Lawphil answers that the page does not exist. Leave empty for none.
              </p>
            </div>
          )}
          {save.isError && <ErrorAlert error={save.error} title="Not saved" />}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
            <Button type="submit" disabled={save.isPending}>{entry ? "Save" : "Add"}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** A person confirms a seeded amendment link against the Acts' texts; exports label unverified links as such. */
function VerifyLinkDialog({ link, onClose }: { link: RegistryLink; onClose: () => void }) {
  const api = useApi();
  const queryClient = useQueryClient();
  const [reviewer, setReviewer] = useReviewerName();
  const verify = useMutation({
    mutationFn: () => api.post<RegistryLink>(`/registry/links/${link.id}/verify`, { reviewer_label: reviewer }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["links"] });
      onClose();
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    verify.mutate();
  };
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <form onSubmit={submit} className="space-y-4">
          <DialogHeader>
            <DialogTitle>Verify: {link.source_identifier} {link.relationship} {link.target_identifier}</DialogTitle>
            <DialogDescription>Confirm you checked this relationship in the Acts' own text.</DialogDescription>
          </DialogHeader>
          <div className="space-y-1">
            <Label htmlFor="link-reviewer">Your name</Label>
            <Input id="link-reviewer" required maxLength={200} value={reviewer} onChange={(e) => setReviewer(e.target.value)} />
          </div>
          {verify.isError && <ErrorAlert error={verify.error} title="Not verified" />}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
            <Button type="submit" disabled={verify.isPending}>Verify</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
