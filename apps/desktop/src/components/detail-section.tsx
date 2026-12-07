import { useEffect, useRef, type ReactNode } from "react";

/** Detail opened from a long list renders below it; bring it into view and focus so the click visibly does something. */
export function DetailSection({ label, children }: { label: string; children: ReactNode }) {
  const ref = useRef<HTMLElement>(null);
  useEffect(() => {
    ref.current?.scrollIntoView?.({ behavior: "smooth", block: "start" });
    ref.current?.focus({ preventScroll: true });
  }, []);
  return (
    <section ref={ref} tabIndex={-1} aria-label={label} className="scroll-mt-4 outline-none">
      {children}
    </section>
  );
}
