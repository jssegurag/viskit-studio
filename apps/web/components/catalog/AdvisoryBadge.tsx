import { cn } from '@/lib/utils';

/**
 * Expone el estado advisory del ADR-009: los kits con locale en corren bajo
 * compliance warning-only, por lo que el Catalog debe hacerlo visible de un
 * vistazo (plan AC #3: "los kits con advisory=true se exponen claramente").
 *
 * Puramente presentacional — el padre decide si renderizar según
 * `kit.locale` ∈ {'en', 'en-US', ...}.
 */
export function AdvisoryBadge({ label, className }: { label: string; className?: string }) {
  return (
    <span
      aria-label={label}
      className={cn(
        'inline-flex items-center gap-s-1 rounded-pill border border-warning/40 bg-warning/10 px-s-2 py-px text-[10px] font-medium uppercase tracking-wide text-warning',
        className
      )}
    >
      <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-warning" />
      <span>{label}</span>
    </span>
  );
}
