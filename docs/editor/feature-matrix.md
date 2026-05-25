# Matriz de funcionalidades del editor de Viskit

Esta matriz es la puerta de la versión para la refactorización del editor aprobada en
`.omx/plans/ralplan-editor-refactor-implementation.md`. Una fila solo puede pasar a **Done** cuando
tiene archivos de implementación, cobertura automatizada y ninguna deuda de compatibilidad conocida.
Las filas que usan un equivalente probado deben nombrar el comportamiento admitido y la evidencia
explícita automatizada o de aprobación opcional de la versión.

## Leyenda de estado

- **Done** — implementado y cubierto por pruebas automatizadas o un flujo verificado existente.
- **Core ready** — existe el contrato headless de documento/herramienta/historial; la implementación
  de UI o píxeles tiene evidencia automatizada acotada y la evidencia opcional de aprobación es
  explícita.
- **Existing flow** — el comportamiento actual del editor permanece en verde mientras avanza la
  migración.
- **Tested equivalent** — el comportamiento de la versión es intencionalmente más acotado que el
  enunciado del PRD, con evidencia automatizada que prueba el equivalente admitido y los controles
  no admitidos ocultos/deshabilitados.

## Guardas de la fase 0/1

| Grupo de capacidad | Estado | Responsable/archivos de implementación | Cobertura / puerta |
| --- | --- | --- | --- |
| Apertura de imagen de Viskit por `image_id` | Existing flow | `apps/web/app/[locale]/editor/[image_id]/page.tsx`, `apps/web/components/editor/EditorRoot.tsx`, `apps/web/lib/editor/route.ts` | Smoke de decodificación de ruta y del componente shell del editor vía `pnpm --filter @viskit/web test:editor-component-smoke`; las pruebas de la ruta de bytes de imagen permanecen en verde. |
| Esquema versionado del documento del editor | Core ready | `apps/web/lib/editor/document.ts`, `apps/web/lib/editor/serialization.ts` | `pnpm --filter @viskit/web test:editor-core` |
| JSON versionado del proyecto / estado de diseño | Core ready con reconciliación del wrapper | `apps/web/lib/editor/serialization.ts`, `apps/web/lib/api/images.ts`, `apps/api/routes/images.py` | Pruebas de serialización del núcleo del editor más pruebas envueltas de guardar/importar/exportar proyecto en `apps/api/test_images_routes.py`. |
| Modelo de capas e invariantes de selección | Core ready | `apps/web/lib/editor/layers.ts`, `apps/web/lib/editor/document.ts` | `pnpm --filter @viskit/web test:editor-core` |
| Modelo de canvas/capas | Core ready con retroalimentación visible de estado | `apps/web/lib/editor/document.ts`, `apps/web/lib/editor/layers.ts`, `apps/web/components/editor/CanvasStage.tsx` | Pruebas del núcleo del editor, smoke de componentes y verificaciones de guarda para los estados de carga/error del canvas. |
| Modelo de comandos tipados/historial | Core ready | `apps/web/lib/editor/history.ts`, `apps/web/components/editor/HistoryTimeline.tsx` | `pnpm --filter @viskit/web test:editor-core`; el smoke de componentes cubre el comportamiento de foco y salto del cursor. |
| Contrato del registro de herramientas | Core ready | `apps/web/lib/editor/tools.ts` | `pnpm --filter @viskit/web test:editor-core`; los controles no admitidos ocultos/deshabilitados permanecen filtrados o inertes. |
| Límite del adaptador de Fabric | Core ready | `apps/web/lib/editor/adapters/fabric.ts`, `apps/web/lib/editor/test-hooks.ts` | Pruebas de descriptores del adaptador y guardas de los test hooks no productivos. |
| Superposición de texto OCR actual | Existing flow | `apps/web/components/editor/TextLayerOverlay.tsx`, `apps/web/components/editor/CanvasStage.tsx` | Las pruebas de guarda cubren la retroalimentación al operador en OCR vacío/error y los contratos estables de la superposición. |
| Flujo actual de máscara/guardado de inpaint | Existing flow | `apps/web/components/editor/EditorRoot.tsx`, `apps/web/hooks/use-inpaint.ts`, `apps/web/lib/api/images.ts` | El comportamiento existente de la API y las guardas de estado de ToolOptionsPanel siguen cubiertos. |
| Guardar reemplazar/copiar para activos de Viskit | Existing flow | `apps/web/lib/api/images.ts`, `apps/api/routes/images.py` | Pruebas de guardar reemplazar/copiar y de flujo de activos en `apps/api/test_images_routes.py`. |
| Flujo de máscara de inpaint con IA | Existing flow; Core ready para el estado del comando de máscara | `apps/web/components/editor/EditorRoot.tsx`, `apps/web/components/editor/ToolOptionsPanel.tsx`, `apps/api/routes/images.py` | Verificaciones existentes de ruta/unitarias de inpaint más pruebas de guarda para los estados visibles deshabilitado/streaming. |

## Matriz de capacidades requeridas por el PRD

| Grupo del PRD | Capacidad objetivo para la versión | Estado actual | Puerta de implementación / cobertura |
| --- | --- | --- | --- |
| Seleccionar, mover y transformar | Seleccionar capas, mover/transformar capa seleccionada, atajos de teclado | Core ready con flujo visible de seleccionar/mover | `apps/web/lib/editor/commands.ts`, `apps/web/lib/editor/tools.ts`, `ToolRail.tsx`, `CanvasStage.tsx`; `pnpm --filter @viskit/web test:editor-core`, `pnpm --filter @viskit/web test:editor-component-smoke`, typecheck y build. El smoke de atajos/foco del componente está cubierto; la captura del canvas en el navegador puede adjuntarse como evidencia opcional de la versión. |
| OCR de texto como capas editables | Los recuadros de OCR se convierten en capas de texto editables con historial | Existing flow; Core ready para capas `ocr-text` | `TextLayerOverlay.tsx`, `CanvasStage.tsx`, `LayerPanel.tsx`, y las pruebas de guarda cubren la retroalimentación de OCR vacío/error, contratos de capa y controles seguros para el foco. |
| Máscara de inpaint con IA | El draw/commit/success/error/abort de la máscara se reconcilia como comando de historial | Existing flow; Core ready para la capa `mask` + comando `ai.inpaint.commit` | `ToolOptionsPanel.tsx`, `use-inpaint.ts` y las pruebas de la ruta de la API preservan los estados terminales; la captura mockeada de stream/navegador puede adjuntarse como evidencia opcional de la versión. |
| Recortar, redimensionar, rotar y voltear | Los comandos de transformación rasterizada actualizan dimensiones de documento/canvas/exportación | Core ready para comandos headless | `apps/web/lib/editor/commands.ts`, `document.ts`, `adapters/fabric.ts`; las pruebas de comandos del núcleo del editor pasan y el smoke del helper de exportación/descarga del componente está cubierto. |
| Pincel, lápiz, borrador, relleno y selector de color | Capas de trazos de pintura y herramientas de edición de píxeles | Core ready para capas/comandos de pintura | Serialización headless de capas de pintura y smoke de rendimiento pasan; la captura visible en navegador de edición de píxeles puede adjuntarse como evidencia opcional de la versión. |
| Selección de píxeles / equivalente de varita mágica | Selección de píxeles/regiones con respaldo documentado si es necesario | Core ready para el modelo de selección por máscara | El modelo de selección, los comandos de máscara y la cobertura de descriptores del adaptador pasan; la captura en navegador de selección avanzada visible al usuario puede adjuntarse como evidencia opcional de la versión. |
| Formas y anotaciones | Rectángulo, elipse, polígono, línea, flecha, pluma como capas vectoriales | Core ready para capas/comandos vectoriales | Los comandos de capas vectoriales y las pruebas del adaptador pasan; el smoke del helper de exportación/descarga del componente está cubierto. |
| Marca de agua y superposición de imagen | Superposición de imagen importada con opacidad/transformación/historial | Core ready para el modelo de superposición rasterizada | Los comandos de capa rasterizada, opacidad/transformación, persistencia de proyecto y smoke del helper de exportación del componente están cubiertos. |
| Herramientas tipo clonar, desenfocar, enfocar, desaturar y relleno por contenido | Implementar herramientas factibles o equivalente probado documentado | Tested equivalent: herramientas destructivas no admitidas ocultas; metadatos de filtros reversibles cubiertos | `apps/web/lib/editor/tools.ts` no expone herramientas inertes de clonar/relleno por contenido; `layers.ts`, `commands.ts` y las pruebas del núcleo del editor cubren los metadatos de filtros reversibles para ajustes tipo desenfocar/enfocar/desaturar. |
| Filtros y ajustes finos | Brillo, contraste, tono/saturación/luminancia, calidez, escala de grises, negativo, presets | Core ready para comandos de filtros reversibles | `commands.ts` y `layers.ts` cubren los metadatos/clamping de filtros; la captura visible de la UI/navegador de filtros puede adjuntarse como evidencia opcional de la versión. |
| Operaciones del panel de capas | Orden, selección, visibilidad, bloqueo, opacidad, renombrar, duplicar, fusionar, aplanar, eliminar | Core ready con cobertura de foco en componentes | `LayerPanel.tsx` expone IDs de prueba estables para filas/acciones, controles de teclado/foco, guardas para la imagen base deshabilitada y cobertura de guardas. |
| Paneles UI del workspace | Riel de herramientas, canvas, panel de capas, opciones de herramienta, historial, controles de importar/exportar | Core ready con cableado visible | `EditorRoot.tsx`, `ViskitEditor.tsx`, `ToolRail.tsx`, `LayerPanel.tsx`, `ToolOptionsPanel.tsx`; los contratos estáticos, typecheck, build y `pnpm --filter @viskit/web test:editor-component-smoke` pasan para el smoke de ruta/exportación/teclado/foco. |
| Importación de archivo local / arrastrar y soltar / pegar / data URL / importación por URL | Archivo local, arrastrar/soltar, pegar, data URL, URL segura para CORS | Core ready para rutas de proyecto/archivo local/data URL | `apps/web/lib/api/images.ts`, `apps/api/routes/source_images.py` y las pruebas de imagen de origen del backend cubren data URL, importación de imagen existente, preservación de BMP/TIFF/GIF y rechazo de imágenes no admitidas. La captura en navegador de arrastrar/soltar/pegar/URL remota puede adjuntarse como evidencia opcional del operador. |
| Exportar PNG/JPEG/WebP y JSON de proyecto | PNG/JPEG/WebP más JSON de proyecto | Core ready con controles visibles de exportación | `EditorRoot.tsx`, `ViskitEditor.tsx`, `apps/web/lib/editor/downloads.ts`, `lib/api/images.ts`; las pruebas de exportación de proyecto del backend y el smoke del nombre de archivo/MIME/data URL de descarga del componente pasan. |
| Soporte de BMP/TIFF/GIF animado o equivalente probado | Soporte de importación/exportación o equivalente probado documentado | Tested equivalent: la importación de origen preserva los bytes BMP/TIFF/GIF; la exportación rasterizada permanece en PNG/JPEG/WebP | `apps/api/routes/source_images.py` acepta y almacena `image/bmp`, `image/tiff` e `image/gif`; `apps/api/test_images_routes.py` verifica los bytes preservados y el rechazo de SVG no admitido. |
| JSON de proyecto/estado de diseño | Guardar/cargar estado versionado del documento con hooks de migración | Core ready con persistencia envuelta de UI/backend | `serialization.ts`, `EditorRoot.tsx`, `lib/api/images.ts`, `apps/api/routes/images.py`; las pruebas del núcleo del editor y de las rutas del backend pasan para el JSON envuelto del proyecto del frontend y la exportación canónica del backend. |
| Historial de comandos tipados / puntos de control dirty | Undo/redo, historial con tope, puntos de control de guardado, estado dirty | Core ready | `apps/web/lib/editor/history.ts`; `pnpm --filter @viskit/web test:editor-core`. |
| API configurable de embed del editor de Viskit | Grupos habilitados, herramienta por defecto, tema/locale, callbacks, refs imperativas de exportar/actualizar | Core ready con wrapper público | `ViskitEditor.tsx`, `EditorRoot.tsx`, `tools.ts`; typecheck/build pasan, y el smoke de componente para ruta/exportación/teclado/foco cubre el shell público. |
| Guardas de rendimiento | Imagen grande, 30 capas, 100 comandos de historial | Core ready para smoke headless | `apps/web/lib/editor/core-tests.ts` cubre documento de 4096px, 30 capas OCR, 120 comandos limitados a 100; el smoke de exportación del componente pasa. La captura visual de rendimiento en navegador puede adjuntarse como evidencia opcional de la versión. |
| Licencias y atribución | Atribución MIT para código copiado/derivado de Filerobot/miniPaint | Done para la fase 0/1: no se incorporó código de referencia copiado | Agregar atribución antes de cualquier port directo futuro; el código propio actual no tiene dependencia de código de referencia copiado. |
| Puertas de calidad y auditoría de versión | Lint, typecheck, pruebas de Python, build web, smoke de rendimiento/UX, auditoría sin código antiguo | Core ready / puertas finales de integración en verde después de la tarea 4 | `docs/editor/release-audit.md`; las puertas finales son `make test`, `make lint`, `make typecheck`, `make web-build`, núcleo del editor, smoke de componentes, verificaciones de esquema y pruebas de guarda. |

## Puerta de versión

Reglas para declarar listo para versión:

1. Cada fila anterior debe ser **Done**, **Core ready**, **Existing flow** o **Tested equivalent**
   con archivos de implementación y evidencia automatizada nombrados en la matriz.
2. `make lint`, `make typecheck`, `uv run python -m unittest discover` y `make web-build` deben
   pasar después de integrar los cambios del carril de los workers.
3. No puede permanecer comportamiento duplicado del editor antiguo/nuevo fuera de un límite
   intencional de adaptador.
4. El resumen del PR debe enlazar esta matriz y listar la evidencia opcional de navegador/aprobación
   por separado de la completitud de la implementación.
