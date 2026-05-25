# Arquitectura del editor de Viskit

La refactorización utiliza un núcleo de editor propio para Viskit con Fabric como adaptador, no como
modelo de estado público. El núcleo es intencionalmente headless para que los contratos de documento,
capa, herramienta, historial y JSON de proyecto puedan probarse antes de que se expanda la amplitud
de la interfaz de usuario.

## Límites

| Límite | Posee | No debe poseer |
| --- | --- | --- |
| Núcleo del documento del editor (`apps/web/lib/editor/document.ts`) | Tamaño del canvas, metadatos de origen, capas seleccionadas, ajustes de exportación, lista de capas | Estado de React, instancias de objetos Fabric, llamadas a la API |
| Núcleo de capas (`apps/web/lib/editor/layers.ts`) | Unión de capas, ordenamiento, visibilidad, bloqueo, opacidad, duplicación, invariantes de renombrado/reordenado | Disposición de paneles, mutación directa del canvas |
| Registro de herramientas (`apps/web/lib/editor/tools.ts`) | IDs estables de herramientas, grupos, atajos, compatibilidad con capas, semántica del historial, filtrado de configuración | Renderizado de botones de herramientas o funcionalidades anunciadas incompletas |
| Núcleo del historial (`apps/web/lib/editor/history.ts`) | Comandos tipados, cursor de undo/redo, tope, punto de control de guardado, estado dirty | Almacenamiento de snapshots de Fabric como única fuente de verdad |
| Serialización (`apps/web/lib/editor/serialization.ts`) | Parseo/serialización del JSON del proyecto, versión del esquema, hooks de migración, validación | Persistencia de red o verificaciones de propiedad del backend |
| Adaptador de Fabric (`apps/web/lib/editor/adapters/fabric.ts`) | Traducción de capas del documento a descriptores compatibles con Fabric | Estado público de la API, ciclo de vida de React, importación de `fabric` durante la inicialización del módulo |

## Flujo de datos

1. Creación de un documento versionado: un id de imagen de Viskit (`kit-slot:*`, `asset:*`, u otra
   fuente compatible) crea un
   `ViskitEditorDocument` con metadatos de origen y una capa base de imagen.
2. Las herramientas de la interfaz despachan comandos tipados contra el núcleo del documento.
3. El historial almacena entradas de comandos y puntos de control opcionales del documento; las
   ramas de redo se limpian cuando se agrega un nuevo comando después de un undo.
4. Los adaptadores proyectan el documento headless al estado de renderizado específico de cada motor.
   El adaptador de Fabric actualmente devuelve descriptores serializables para que los módulos
   seguros para SSR puedan probar el límite sin importar Fabric.
5. La exportación/importación del JSON del proyecto utiliza el serializador versionado y el hook de
   migración antes de aceptar un documento.

## Guardas contra deuda técnica

- Metadatos del registro de herramientas: una herramienta se registra solo cuando tiene id estable,
  grupo, clave de etiqueta, contrato de atajo/cursor, compatibilidad con capas, semántica del historial
  y id de prueba.
- Los comandos tipados son la única ruta de mutación admitida para cambios al documento que sean
  conscientes del historial.
- Las capacidades sin una UI visible publicada permanecen en `docs/editor/feature-matrix.md` como
  filas equivalentes-probadas o con alcance de aprobación; no se exponen como herramientas
  completadas.
- Los objetos de Fabric son internos del adaptador. El estado público del editor es el esquema de
  documento/capa/comando.
- Los flujos de OCR, inpaint y guardar reemplazar/copiar deben permanecer en verde mientras su UI
  migra al nuevo modelo.
- Cualquier código de referencia MIT copiado o derivado sustancialmente debe llevar atribución en el
  código fuente y en los documentos de versión antes del merge.

## Guardas de migración y eliminación

- El código antiguo del editor solo puede eliminarse después de que la ruta de reemplazo posea la
  fila correspondiente de la matriz y tenga cobertura automatizada del comportamiento visible para
  el usuario.
- Durante la migración, los contratos compartidos de OCR, inpaint, guardado y carga de proyecto
  permanecen detrás de adaptadores delgados en lugar de flujos duplicados o bifurcados.

## Andamiaje de la estrategia de pruebas

- Estado del núcleo: `pnpm --filter @viskit/web test:editor-core`.
- Persistencia del backend y contratos de activos de Viskit: `uv run python -m unittest apps.api.test_images_routes`.
- Guardas de la versión: `uv run python -m unittest tests.test_editor_phase0_guardrails`.
- Las puertas completas siguen siendo `make lint`, `make typecheck`, `uv run python -m unittest discover` y
  `make web-build`.

## Lista de verificación de auditoría sin deuda técnica

- Las filas de la matriz de funcionalidades coinciden con la UI publicada y el comportamiento del backend.
- Las herramientas visibles son funcionales u ocultas; no se publican controles inertes.
- La atribución, la revisión de dependencias, el smoke de rendimiento y la eliminación de código antiguo se registran en
  `docs/editor/release-audit.md`.

## Puntos de extensión

- Agrega una capa extendiendo la unión `EditorLayer` y la validación del serializador.
- Agrega una herramienta declarando un `EditorToolDefinition` en `tools.ts`, luego agregando handlers
  de comandos, UI de opciones, soporte en el adaptador y pruebas antes de marcar la fila de la
  matriz como Done.
- Agrega un renderer mapeando `ViskitEditorDocument` al estado de un adaptador sin cambiar los
  consumidores del esquema del documento.
- Agrega persistencia almacenando el JSON serializado del proyecto junto con los metadatos de origen
  de Viskit; las verificaciones de propiedad y seguridad de rutas pertenecen a las rutas del backend,
  no al serializador del cliente.

## Comandos de verificación

```bash
pnpm --filter @viskit/web test:editor-core
pnpm --filter @viskit/web typecheck
pnpm --filter @viskit/web lint
```

La verificación completa de la versión sigue siendo la puerta de calidad aprobada:

```bash
make lint
make typecheck
uv run python -m unittest discover
make web-build
```
