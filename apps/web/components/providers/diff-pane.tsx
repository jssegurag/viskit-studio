'use client';

import * as React from 'react';
import { Diff, Hunk, parseDiff } from 'react-diff-view';

import { cn } from '@/lib/utils';

import 'react-diff-view/style/index.css';

export interface DiffPaneProps {
  title: string;
  yaml: string;
  /** YAML opcional contra el cual hacer el diff. Cuando se provee, se renderiza el diff unificado. */
  compareTo?: string;
  /** Cuando es true, renderiza un textarea editable sobre el YAML para "Save merged". */
  editable?: boolean;
  onChange?: (next: string) => void;
  className?: string;
}

function buildUnifiedDiff(left: string, right: string): string {
  // Fabricador de diff de mínimo overhead: produce una cadena con forma de
  // unified-diff tratando cada línea de `left` como eliminada y cada línea
  // de `right` como agregada. Aceptable para nuestra UX de 3 paneles — el
  // panel izquierdo es pequeño (<1KB típico) y nunca necesitamos un *verdadero*
  // algoritmo de diff para la forma cableada porque react-diff-view solo parsea,
  // no computa.
  const lhs = left.split('\n');
  const rhs = right.split('\n');
  const header = `--- a/config.yaml\n+++ b/config.yaml\n@@ -1,${lhs.length} +1,${rhs.length} @@`;
  const removed = lhs.map((l) => `-${l}`).join('\n');
  const added = rhs.map((l) => `+${l}`).join('\n');
  return `${header}\n${removed}\n${added}`;
}

export function DiffPane({ title, yaml, compareTo, editable, onChange, className }: DiffPaneProps) {
  const files = React.useMemo(() => {
    if (!compareTo) return null;
    const raw = buildUnifiedDiff(compareTo, yaml);
    try {
      return parseDiff(raw, { nearbySequences: 'zip' });
    } catch {
      return null;
    }
  }, [compareTo, yaml]);

  return (
    <section
      aria-label={title}
      className={cn(
        'flex flex-col gap-s-2 rounded-card border border-border-subtle bg-surface-01 p-s-3',
        className
      )}
    >
      <header className="font-mono text-xs uppercase tracking-wider text-ink-faint">{title}</header>
      {editable ? (
        <textarea
          aria-label={`Edit ${title}`}
          value={yaml}
          onChange={(e) => onChange?.(e.target.value)}
          className="min-h-[260px] w-full resize-y rounded-input border border-border-subtle bg-ink-base p-s-2 font-mono text-xs text-ink-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
        />
      ) : files && files.length > 0 ? (
        <div className="max-h-[260px] overflow-auto rounded-input border border-border-subtle bg-ink-base font-mono text-xs">
          {files.map((file) => (
            <Diff
              key={`${file.oldRevision ?? 'a'}-${file.newRevision ?? 'b'}`}
              viewType="unified"
              diffType={file.type}
              hunks={file.hunks}
            >
              {(hunks) => hunks.map((hunk) => <Hunk key={hunk.content} hunk={hunk} />)}
            </Diff>
          ))}
        </div>
      ) : (
        <pre className="max-h-[260px] overflow-auto rounded-input border border-border-subtle bg-ink-base p-s-2 font-mono text-xs text-ink-secondary">
          {yaml}
        </pre>
      )}
    </section>
  );
}
