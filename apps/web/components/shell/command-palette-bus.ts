'use client';

/**
 * Pub/sub diminuto que el Topbar usa para pedirle a CommandPalette que se
 * abra sin levantar el estado hacia el layout. Evita un context provider
 * para un único booleano.
 */
type Listener = () => void;

const listeners = new Set<Listener>();

export function subscribeOpenCommandPalette(listener: Listener): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function openCommandPalette(): void {
  for (const l of Array.from(listeners)) l();
}
