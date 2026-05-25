/**
 * Tipos compartidos para el editor de retoque de texto del EPIC-5.
 *
 * El modelo de historial estilo command-pattern almacena un snapshot serializado
 * de fabric con cada operación y limita el crecimiento del stack en el sitio
 * de llamada.
 */
export type OpType = 'edit_text' | 'move_layer' | 'inpaint' | 'revert';

export type EditorActiveTool = 'select' | 'text' | 'move' | 'inpaint' | null;

export interface EditorLayerSummary {
  id: string;
  label: string;
  kind: 'base-image' | 'ocr-text' | 'inpaint-mask' | 'fabric-object';
  visible: boolean;
  locked: boolean;
  opacity: number;
  selected: boolean;
}

export interface Command {
  id: string;
  op_type: OpType;
  payload: unknown;
  /** Resultado de `fabric.toJSON(['customProps'])` serializado a string. */
  snapshot_json: string;
  /** Timestamp de reloj en milisegundos desde epoch. */
  ts: number;
}

/**
 * Máscara de inpaint en coordenadas del canvas. La forma refleja `InpaintRequest.mask_box`
 * en `apps/web/hooks/use-inpaint.ts` — mismos nombres de campo para que la caja
 * pueda pasarse directamente al backend.
 */
export interface MaskBox {
  x: number;
  y: number;
  w: number;
  h: number;
}

/**
 * Handle imperativo expuesto por `CanvasStage` vía `React.forwardRef`. Permite
 * que la UI de máscara en `EditorRoot` controle fabric.js sin suscribirse a un
 * re-render en cada evento de fabric.
 */
export interface CanvasStageHandle {
  /** Enfoca el fabric.Text en el índice de caja OCR dado. No hace nada si no existe. */
  selectByOcrIndex: (index: number) => void;
  /** Crea o enfoca una capa de texto editable a partir de una caja OCR. */
  upsertTextLayerFromOcr: (
    index: number,
    box: { x: number; y: number; w: number; h: number; text: string }
  ) => void;
  /** Crea una capa de texto editable de usuario, opcionalmente en una coordenada del canvas. */
  addTextLayer: (point?: { x: number; y: number }) => void;
  /** Elimina el rectángulo de máscara activo (se llama al éxito del inpaint o al resetear la máscara). */
  clearMaskRect: () => void;
  /** Aplica el historial del editor y restaura el snapshot de fabric correspondiente. */
  undo: () => void;
  /** Re-aplica el siguiente snapshot del historial del editor. */
  redo: () => void;
  /** Selecciona una capa del editor respaldada por Fabric usando su id estable. */
  selectLayerById: (layerId: string) => void;
  /** Alterna la visibilidad de una capa del editor respaldada por Fabric. */
  setLayerVisibility: (layerId: string, visible: boolean) => void;
  /** Alterna el bloqueo/seleccionabilidad de una capa respaldada por Fabric. */
  setLayerLocked: (layerId: string, locked: boolean) => void;
  /** Mueve una capa respaldada por Fabric arriba/abajo en el stack. */
  moveLayer: (layerId: string, direction: 'up' | 'down') => void;
  /** Elimina una capa respaldada por Fabric. La imagen base intencionalmente no es eliminable. */
  deleteLayer: (layerId: string) => void;
  /** Establece la opacidad de una capa respaldada por Fabric, acotada a 0..1 por el llamador. */
  setLayerOpacity: (layerId: string, opacity: number) => void;
  /** Exporta el canvas actual como data URL PNG para guardado explícito. */
  exportPngDataUrl: () => string | null;
  /** Exporta el canvas actual como data URL raster para descargas. */
  exportImageDataUrl: (options?: {
    format?: 'png' | 'jpeg' | 'webp';
    quality?: number;
  }) => string | null;
  /** Construye un documento de editor versionado desde el estado actual de capas respaldadas por Fabric. */
  exportEditorDocument: (input: {
    id?: string;
    imageId: string;
    imageUrl: string;
    width: number;
    height: number;
    activeToolId: string;
    enabledToolGroups: string[];
  }) => import('@/lib/editor/document').ViskitEditorDocument | null;
  /** Carga un documento de editor versionado dentro del canvas de Fabric. */
  loadEditorDocument: (
    document: import('@/lib/editor/document').ViskitEditorDocument
  ) => Promise<void>;
  /** Exporta el snapshot actual de Fabric para checkpoints del historial de producción. */
  exportFabricSnapshot: () => unknown | null;
  /** Cantidad de objetos fabric en el canvas (máscara + capas de texto). Para pruebas. */
  getObjectCount: () => number;
}
