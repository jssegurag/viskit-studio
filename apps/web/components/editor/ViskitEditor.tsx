'use client';

import * as React from 'react';

import {
  EditorRoot,
  type EditorRootHandle,
  type EditorRootProps,
} from '@/components/editor/EditorRoot';

export type ViskitEditorHandle = EditorRootHandle;
export type ViskitEditorProps = EditorRootProps;

/**
 * Superficie pública e integrable del editor.
 *
 * `EditorRoot` sigue siendo la implementación dueña de la ruta. `ViskitEditor`
 * es el wrapper de integración estable para llamadores que necesitan
 * configuración de herramientas, callbacks y refs imperativos de
 * export/save/load sin depender de los internals de la ruta.
 */
export const ViskitEditor = React.forwardRef<ViskitEditorHandle, ViskitEditorProps>(
  function ViskitEditor(props, ref) {
    return <EditorRoot ref={ref} {...props} />;
  }
);

ViskitEditor.displayName = 'ViskitEditor';
