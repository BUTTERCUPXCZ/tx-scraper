import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { label } from "@/lib/types";

const ALL = "all";

/** A labelled select over a closed vocabulary, with "All" meaning no filter (undefined). */
export function FilterSelect({
  name, values, value, onChange, allowAll = true,
}: {
  name: string;
  values: readonly string[];
  value: string | undefined;
  onChange: (value: string | undefined) => void;
  allowAll?: boolean;
}) {
  const items = [...(allowAll ? [{ value: ALL, label: `All` }] : []), ...values.map((v) => ({ value: v, label: label(v) }))];
  return (
    <Select items={items} value={value ?? ALL} onValueChange={(v) => onChange(v === ALL || v === null ? undefined : String(v))}>
      <SelectTrigger aria-label={name} className="min-w-40">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {items.map((item) => (
          <SelectItem key={item.value} value={item.value}>
            {item.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
