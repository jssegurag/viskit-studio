import * as React from 'react';

import { cn } from '@/lib/utils';

import type { QueueStageStatus } from '@/hooks/use-queue-active';

const STAGE_CLS: Record<QueueStageStatus, string> = {
  done: 'bg-success',
  active: 'bg-accent',
  queued: 'bg-surface-03',
};

export interface QueueProgressProps {
  stages: QueueStageStatus[];
  ariaLabel?: string;
  className?: string;
}

/**
 * Stepper de etapas de cinco pasos. Cada barra se renderiza con 4px de alto y
 * gaps de 2px para que una fila de 5 quepa dentro de una fila de la cola
 * sin opacar la columna del nombre.
 */
export function QueueProgress({ stages, ariaLabel, className }: QueueProgressProps) {
  return (
    <output
      aria-label={ariaLabel ?? 'Queue progress'}
      className={cn('inline-flex h-2 items-center gap-s-1', className)}
    >
      {stages.map((stage, i) => (
        <span
          // biome-ignore lint/suspicious/noArrayIndexKey: positional stage bars
          key={i}
          aria-hidden="true"
          className={cn('h-1.5 w-6 rounded-pill', STAGE_CLS[stage])}
        />
      ))}
    </output>
  );
}
