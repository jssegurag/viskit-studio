'use client';

import * as React from 'react';

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';

/**
 * EPIC-9 SharedDrawerShell — chrome visual compartido por los drawers de Vault y Catalog.
 *
 * Envuelve la variante right-side de {@link DialogContent} agregada en
 * ADR-EPIC9-001. Los consumidores son dueños del título y el body; el shell
 * es dueño de la animación, focus trap (default de Radix Dialog), cierre por
 * ESC + backdrop, y un header sticky.
 */
export interface SharedDrawerShellProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: React.ReactNode;
  description?: React.ReactNode;
  children: React.ReactNode;
  testId?: string;
  /** Etiqueta ARIA para la raíz del dialog cuando ``title`` no es una cadena plana. */
  ariaLabel?: string;
}

export function SharedDrawerShell({
  open,
  onOpenChange,
  title,
  description,
  children,
  testId,
  ariaLabel,
}: SharedDrawerShellProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        side="right"
        data-testid={testId}
        aria-label={ariaLabel}
        className="overflow-hidden"
      >
        <DialogHeader className="border-b border-border-subtle pb-s-3 text-left">
          <DialogTitle>{title}</DialogTitle>
          {description ? <DialogDescription>{description}</DialogDescription> : null}
        </DialogHeader>
        <div className="flex-1 overflow-y-auto pr-s-1">{children}</div>
      </DialogContent>
    </Dialog>
  );
}
