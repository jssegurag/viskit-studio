'use client';

import * as React from 'react';

import { applyTheme, readStoredTheme } from '@/components/shell/theme-toggle-helpers';

/**
 * En el primer mount del cliente, hidratar <html data-theme="..."> desde
 * localStorage. No se lee el tema en SSR porque la persistencia es
 * solo en cliente (sin cookies por diseño para v1; revisitar con la
 * mitigación de FOUC en EPIC-10).
 */
export function ThemeProvider({ children }: { children: React.ReactNode }) {
  React.useEffect(() => {
    applyTheme(readStoredTheme());
  }, []);
  return <>{children}</>;
}
