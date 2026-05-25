# Viskit Studio

Mesa de trabajo visual para productos, autohospedada.

![Vista previa de generación en la mesa de trabajo de Viskit Studio](docs/assets/intro/workbench-generation-preview.png)

| Vista previa de imagen y edición secundaria | Resumen del paquete de producto |
| --- | --- |
| ![Diálogo de vista previa de imagen](docs/assets/intro/asset-preview-dialog.png) | ![Ejemplo de paquete visual de producto](docs/assets/intro/marketing-kit-overview.jpg) |

## Qué puedes hacer ahora

- Carga de imágenes de producto
- Reconocimiento de información del producto
- Brief estructurado
- Edición del plan de salida
- Soporte para imágenes con fondo blanco, imágenes con modelo, pruebas de uso / fotos de compradores, banners, módulos de detalle y paquetes de 14 imágenes
- Cola de tareas de generación
- Vista previa, descarga, eliminación y edición secundaria de imágenes
- Biblioteca de plantillas
- Configuración de proveedores
- SQLite / PostgreSQL

## Próximos pasos

- Soporte para embeddings vectoriales de recursos: construir un índice de embeddings para plantillas, imágenes generadas históricamente, imágenes de referencia subidas por el usuario y recursos reutilizables.
- Soporte para recuperación de recursos de referencia: buscar composiciones, colores, escenas y casos de éxito históricos similares según el brief del producto, la categoría, la posición de imagen objetivo, el tamaño de la plataforma y la intención de estilo.
- Los vectores solo funcionan como una capa de referencia de recursos: la recuperación por vectores no determina directamente la imagen final, solo se usa para encontrar recursos, composiciones y pistas de estilo de referencia.
- Composición mejorada del prompt: combinar la información del producto, el objetivo de la plantilla, las características de los recursos de referencia, las restricciones de marca, el bloqueo de color y las restricciones negativas en prompts de generación de imágenes más estables.
- Soporte para unificación de estilo con imágenes de referencia: las imágenes de referencia filtradas pueden usarse como entrada de image edit / reference image, entregándolas a modelos de generación de imágenes que soporten esa capacidad para unificar el estilo visual.
- Establecer un ciclo de retroalimentación: los resultados descargados, adoptados, editados o descartados por el usuario se reescriben como señales de calidad de los recursos, para usarse en el orden de recuperación posterior.

Flujo de referencia planificado:

```mermaid
flowchart TD
    A["Información del producto / brief / objetivo de plantilla"] --> B["Búsqueda vectorial de material de referencia"]
    B --> C["Filtrar material<br/>Categoría, autorización, marca, color, composición, calidad"]
    C --> D["Combinar prompt<br/>Identidad del producto + objetivo de plantilla + características de referencia + bloqueo de estilo"]
    D --> E["Entrada de imagen de referencia al modelo generador"]
    E --> F["Generar paquete visual con estilo unificado"]
```

## Despliegue con Docker

`docker-compose.yml`:

```yaml
services:
  app:
    image: mayurikano/viskit-studio:latest
    ports:
      - "3068:3000"
    environment:
      DATABASE_URL: sqlite:////app/data/viskit.db
      CONFIG_PATH: /app/data/config.yaml
      IMAGEGEN_OUTPUT_DIR: /app/data/imagegen
      VISKIT_AUTO_MIGRATE: "1"
      VISKIT_BOOTSTRAP_WORKSPACE: "1"
      NEXT_SERVER_API_BASE_URL: http://127.0.0.1:8000
    volumes:
      - ./data:/app/data
    restart: unless-stopped
```

## Despliegue desde el código fuente

Instala `make`:

```bash
# Debian / Ubuntu
sudo apt update && sudo apt install -y make

# macOS
xcode-select --install

# Windows
winget install -e --id GnuWin32.Make
```

Después de instalarlo en Windows, agrega este directorio al `Path` del sistema y reinicia PowerShell / CMD:

```text
C:\Program Files (x86)\GnuWin32\bin
```

Verifica:

```powershell
make -v
```

Preparación:

```bash
make install-prod
```

Construir:

```bash
make build
```

Iniciar:

```bash
make start
```

## Modo desarrollador

```bash
make bootstrap
cp .env.example .env
mkdir -p data
cp config.yaml.example data/config.yaml
make db-migrate
make dev
```

## Verificaciones

```bash
make lint
make typecheck
make test
make web-build
```

## Variables de entorno

| Variable | Uso |
| --- | --- |
| `VISKIT_WEB_PORT` | Puerto web, predeterminado `3068` |
| `VISKIT_DATA_DIR` | Directorio de datos en el host, predeterminado `./data` |
| `VISKIT_DATABASE_URL` | Dirección de la base de datos dentro de Docker, SQLite por defecto |
| `VISKIT_GENERATION_JOB_CONCURRENCY` | Concurrencia de una sola tarea de generación, predeterminado `4` |
| `NEXT_PUBLIC_API_BASE_URL` | Dirección externa de la API del frontend; déjala vacía si se despliega en el mismo origen |
| `OPENAI_API_KEY` | Clave de OpenAI o de una interfaz compatible con OpenAI |
| `ANTHROPIC_API_KEY` | Clave de interfaz compatible con Anthropic |
| `APIMART_API_KEY` | Clave de API Mart |
| `CHATGPT2API_KEY` | Clave de chatgpt2api |
| `CPA_API_KEY` | Clave de CPA / CLIProxyAPI |
| `SUB2API_API_KEY` | Clave de Sub2API |
| `COMPLIANCE_SCREEN_API_KEY` | Clave del servicio de verificación de cumplimiento, opcional |

## Configuración de proveedores

`data/config.yaml`:

```yaml
providers:
  vision:
    protocol: openai_compatible
    base_url: https://api.example.com
    api_key_env: OPENAI_API_KEY
    model: gpt-4o

  llm:
    protocol: openai_compatible
    base_url: https://api.example.com
    api_key_env: OPENAI_API_KEY
    model: gpt-4.1

  image:
    protocol: openai_compatible
    base_url: https://api.example.com
    api_key_env: OPENAI_API_KEY
    model: gpt-image-2

  compliance_screen:
    protocol: openai_compatible
    base_url: https://api.example.com
    api_key_env: OPENAI_API_KEY
    model: gpt-4.1-mini
```

## Interfaz de imágenes

Compatible con OpenAI:

```yaml
providers:
  image:
    protocol: openai_compatible
    base_url: http://your-gateway:3000
    api_key_env: OPENAI_API_KEY
    model: gpt-image-2
```

Endpoints:

- `POST /v1/images/generations`
- `POST /v1/images/edits`

Proxies inversos / gateways generales:

- CPA / CLIProxyAPI: https://github.com/router-for-me/CLIProxyAPI
- Sub2API: https://github.com/Wei-Shaw/sub2api
- New API: https://github.com/QuantumNous/new-api
- chatgpt2api: https://github.com/basketikun/chatgpt2api

`image_generation`:

```yaml
providers:
  image:
    protocol: image_generation
    adapter: chatgpt2api
    base_url: http://host.docker.internal:8317
    api_key_env: CHATGPT2API_KEY
    model: gpt-image-2
```

Adaptadores:

```text
gemini
gemini_openai
openai
chatgpt2api
volcengine_ark
z_image_gitee
jimeng2api
grok
siliconflow_adapter
```

## PostgreSQL

```env
UV_EXTRAS=--extra postgres
VISKIT_DATABASE_URL=postgresql+psycopg://viskit:viskit@postgres:5432/viskit
POSTGRES_DB=viskit
POSTGRES_USER=viskit
POSTGRES_PASSWORD=viskit
```

## Interfaz de resultados de generación

Ejemplo:

```json
{
  "job_id": "gen_xxx",
  "status": "succeeded",
  "outputs": [
    {
      "output_id": "out_xxx",
      "status": "succeeded",
      "image_url": "/api/generation/jobs/gen_xxx/outputs/out_xxx/image",
      "download_url": "/api/generation/jobs/gen_xxx/outputs/out_xxx/image",
      "image_id": "asset:asset_xxx"
    }
  ]
}
```

Respuesta de la imagen:

```text
Content-Type: image/png
Cache-Control: no-store
```

ID de imagen:

```text
asset:{asset_id}
kit-slot:{kit_id}:{slot_id}
```

## Directorios

```text
apps/api/              Backend FastAPI
apps/web/              Frontend Next.js
apps/web/public/minipaint/
                       Recursos estáticos integrados de miniPaint
services/copywriter/   Redacción, cumplimiento, OCR
services/editor/       Edición de imágenes
services/imagegen/     Orquestación de generación de imágenes y plantillas
services/providers/    Adaptadores de proveedores
packages/schemas/      Schemas compartidos
infra/                 PostgreSQL y migraciones
```

## Agradecimientos

- chatgpt2api: https://github.com/basketikun/chatgpt2api
- miniPaint: https://github.com/viliusle/miniPaint

## Licencia

MIT. Consulta [LICENSE](LICENSE).
