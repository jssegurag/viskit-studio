'use client';

import { create } from 'zustand';

import type { Command } from '@/lib/editor/types';

/**
 * Stack de Commands con FIFO acotado para el editor de retoque de texto.
 *
 * Spec §R2:
 *   - Stack limitado a 50; se desaloja el más viejo cuando length excedería 50.
 *   - `push` limpia la rama de redo (semántica estándar del patrón Command).
 *   - `undo` saca el tope de `undoStack` hacia `redoStack`.
 *   - `redo` saca el tope de `redoStack` de vuelta a `undoStack`.
 *   - `jumpTo(index)` trunca/rebalancea de modo que index sea el tope de undo.
 *   - Solo en memoria — nunca persistido (presupuesto AC#3: <300ms escrituras solo de canvas).
 */
export const HISTORY_CAP = 50;

export interface CommandStackState {
  undoStack: Command[];
  redoStack: Command[];
  push: (cmd: Command) => void;
  undo: () => Command | null;
  redo: () => Command | null;
  clear: () => void;
  /**
   * Establece el cursor de modo que `undoStack[index]` sea el nuevo tope.
   * Rango válido: `-1` (vacío) hasta `current.length - 1`.
   * Los índices fuera de rango se acotan; no-op cuando ya está allí.
   */
  jumpTo: (index: number) => void;
}

export const useCommandStack = create<CommandStackState>((set, get) => ({
  undoStack: [],
  redoStack: [],
  push: (cmd) => {
    set((state) => {
      const next = [...state.undoStack, cmd];
      // Desalojo FIFO: descartar las entradas más antiguas que excedan el cap.
      while (next.length > HISTORY_CAP) {
        next.shift();
      }
      return { undoStack: next, redoStack: [] };
    });
  },
  undo: () => {
    const { undoStack } = get();
    if (undoStack.length === 0) return null;
    const top = undoStack[undoStack.length - 1];
    set((state) => ({
      undoStack: state.undoStack.slice(0, -1),
      redoStack: [...state.redoStack, top],
    }));
    return top;
  },
  redo: () => {
    const { redoStack } = get();
    if (redoStack.length === 0) return null;
    const top = redoStack[redoStack.length - 1];
    set((state) => ({
      undoStack: [...state.undoStack, top],
      redoStack: state.redoStack.slice(0, -1),
    }));
    return top;
  },
  clear: () => set({ undoStack: [], redoStack: [] }),
  jumpTo: (index) => {
    set((state) => {
      const combined = [...state.undoStack, ...state.redoStack.slice().reverse()];
      const clamped = Math.max(-1, Math.min(index, combined.length - 1));
      const nextUndo = combined.slice(0, clamped + 1);
      const nextRedo = combined.slice(clamped + 1).reverse();
      return { undoStack: nextUndo, redoStack: nextRedo };
    });
  },
}));
