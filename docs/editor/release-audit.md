# Auditoría de versión del editor de Viskit

Este runbook de auditoría apoya la restricción de versión sin deuda técnica conocida para la
refactorización del editor. Debe completarse durante la fase 6 y actualizarse cada vez que cambie
una guarda de la fase 0.

## Evidencia requerida antes de la versión

| Puerta | Evidencia requerida | Comando o fuente |
| --- | --- | --- |
| Matriz de funcionalidades completa | Cada fila en `docs/editor/feature-matrix.md` nombra archivos de implementación y pruebas automatizadas antes de marcarse como completa o equivalente probado. | Revisar el diff de la matriz en el PR de la versión. |
| Límites de la arquitectura intactos | El estado público del editor sigue siendo un modelo de documento versionado; Fabric permanece detrás de un adaptador. | `docs/editor/architecture.md`; pruebas unitarias del núcleo del editor. |
| Contratos actuales de Viskit preservados | `kit-slot:*` y `asset:*` bytes, forma del OCR, estados terminales de inpaint, creación de edit-result, guardar reemplazar, guardar copiar, importación de imagen de origen y persistencia del JSON de proyecto siguen pasando. | `uv run python -m unittest apps.api.test_images_routes` más pruebas focalizadas de esquema/guarda. |
| Comportamiento del frontend cubierto | Carga de ruta, renderizado del registro, sincronización de capa/canvas, retroalimentación de la capa OCR, estados de inpaint, helpers de guardar/exportar, comportamiento de teclado/foco y helpers de JSON de proyecto tienen evidencia automatizada de componente o unitaria. | `pnpm --filter @viskit/web test:editor-core`; `pnpm --filter @viskit/web test:editor-component-smoke`. |
| Duplicación antiguo/nuevo eliminada | Los componentes del editor reemplazados se eliminan o se reducen a adaptadores delgados documentados; las filas duplicadas de la matriz se eliminan. | Revisión de código más las filas de propiedad de la matriz de funcionalidades. |
| Las herramientas visibles son funcionales | Ninguna herramienta habilitada es una superficie no funcional; las herramientas destructivas no admitidas están ocultas y los controles deshabilitados se bloquean en la ejecución del comando. | Pruebas del registro de herramientas, smoke de componentes y pruebas de guarda. |
| Atribución completa | Cualquier código de referencia MIT copiado o derivado sustancialmente mantiene la atribución. | Comentarios en el código fuente y documentos de versión; la fase 0/1 actualmente usa código propio. |
| Revisión de dependencias completa | Cualquier nueva dependencia del editor tiene notas de licencia, mantenimiento, bundle/rendimiento, SSR y testeabilidad. | Notas de revisión de dependencias en el PR; las dependencias del runner de smoke de componentes están fijadas en `apps/web/package.json` / `pnpm-lock.yaml`. |
| Smoke de rendimiento/UX completo | Imagen grande, historial multi-capa, helpers de exportación, navegación por teclado, estados de foco y controles accesibles pasan el smoke automatizado; la captura visual en navegador se registra por separado si la aprobación lo requiere. | Comandos debajo más evidencia del PR de versión. |
| Puertas de calidad en verde | Lint, typecheck, pruebas de Python y build web pasan. | Comandos debajo. |

## Comandos finales de calidad

```bash
make lint
make typecheck
uv run python -m unittest discover
make web-build
```

## Comandos de verificación dirigidos al editor

```bash
pnpm --filter @viskit/web test:editor-core
pnpm --filter @viskit/web test:editor-component-smoke
uv run python -m unittest tests.test_editor_phase0_guardrails
uv run python -m unittest apps.api.test_images_routes
uv run python -m unittest apps.api.test_schema_contract
```

## Instantánea de integración de tareas finales — 2026-05-22

- La tarea 1 agregó smoke ejecutable de componentes en
  `apps/web/lib/editor/component-smoke-tests.tsx`, cubriendo la decodificación
  de rutas codificadas, el renderizado del shell del editor, los efectos
  secundarios de los helpers de exportación/descarga, los atajos de teclado,
  los controles enfocables de LayerPanel/HistoryTimeline y el comportamiento
  visible de estado deshabilitado.
- La tarea 2 reforzó los contratos visibles de la UI para la versión: los
  controles de fila de LayerPanel tienen IDs de prueba estables y controles de
  foco, los test hooks de Fabric/editor están gateados por
  `NEXT_PUBLIC_VISKIT_EDITOR_TEST_HOOKS` fuera de producción, CanvasStage
  expone retroalimentación de carga/error y TextLayerOverlay expone
  retroalimentación de OCR vacío/error.
- La tarea 3 reconcilió los payloads envueltos de `viskit-editor-project` del
  frontend con el documento del editor persistido/exportado del backend, y
  agregó cobertura de equivalente probado para la imagen de origen para la
  preservación de bytes BMP/TIFF/GIF más el rechazo de SVG no admitido.
- La tarea 4 eliminó las filas duplicadas de la matriz, reemplazó el wording
  obsoleto que bloqueaba la implementación con evidencia explícita de
  equivalente probado, y mantuvo la propiedad final de las puertas en esta
  auditoría.

## Instantánea de evidencia de la tarea 4 — 2026-05-22

- Evidencia de smoke segura para componentes: `apps/web/lib/editor/core-tests.ts`
  incluye la guarda **Smoke de imagen grande / 30 capas / 100 comandos** para
  verificar el documento headless, la proyección de descriptores del adaptador
  de Fabric, el round trip del JSON de proyecto y el comportamiento acotado del
  historial sin dependencias de navegador o canvas.
- Evidencia de contrato de componentes: `tests/test_editor_phase0_guardrails.py`
  verifica IDs de prueba estables, atributos de estado, hooks nativos de estado
  deshabilitado, test hooks del editor gateados, retroalimentación de
  carga/error del canvas y retroalimentación de OCR vacío/error en
  `ToolRail`, `LayerPanel`, `ToolOptionsPanel`, `CanvasStage`, `EditorRoot` y
  `TextLayerOverlay`.
- Escaneo de marcadores de sin deuda técnica: `tests/test_editor_phase0_guardrails.py`
  escanea los documentos de guarda del editor y los puntos de entrada de
  componentes en busca de marcadores no asignados de placeholder o de código
  incompleto.
- Evidencia de control visible deshabilitado: `ToolRail` y `LayerPanel`
  aplican atributos nativos de deshabilitado cuando los controles están
  visualmente deshabilitados, cubriendo la regla de versión de que las
  herramientas ocultas o deshabilitadas no pueden ejecutar comandos a través
  de los click handlers.
- Estado del smoke de rendimiento/UX: el smoke headless de documento grande y
  tope de historial está automatizado. El smoke a nivel de componente para
  ruta, teclado, foco y exportación también está automatizado. La captura
  visual en navegador es evidencia opcional del PR de versión solo cuando se
  requiere captura a nivel de píxel.

## Evidencia opcional de aprobación visual de la versión

- La captura visual completa en navegador con el canvas de Fabric importado
  dinámicamente es evidencia opcional, separada del runner de smoke de
  componentes.
- La navegación en navegador a nivel de fila en `LayerPanel` puede grabarse
  como aprobación visual; el smoke de componentes ya cubre los controles
  enfocables, las acciones de visibilidad, los cambios de opacidad y las
  guardas de la imagen base deshabilitada.
- Arrastrar/soltar, pegar e importar URL remota pueden recibir aprobación
  por navegador/operador si se destacan en las notas de la versión; el data
  URL, la importación de imagen existente, la preservación de BMP/TIFF/GIF y
  el rechazo de SVG no admitido están cubiertos por pruebas del backend.
- El guardado/carga de proyecto cross-stack tiene cobertura de helpers del
  backend y del frontend; la captura de recarga en navegador es evidencia
  opcional del PR de versión si se requiere.

## Notas de auditoría para la fase 0

- El repositorio actual tiene cobertura del backend para los bytes de imagen y
  la semántica de guardado, persistencia de imagen de origen, wrappers del
  JSON de proyecto y smoke de componentes del frontend para
  ruta/exportación/teclado/foco; un runner visual en navegador se rastrea
  intencionalmente por separado de esta evidencia de componentes.
- Los test hooks del navegador están gateados a entornos de prueba no
  productivos y no se cuentan por sí mismos como evidencia pública en
  navegador.
- Si algún archivo usa marcadores de riesgo de versión de placeholder o de
  código incompleto, el PR de versión debe eliminar el código o documentar la
  propiedad y la cobertura automatizada en la matriz de funcionalidades.
