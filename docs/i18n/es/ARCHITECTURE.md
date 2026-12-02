# 🏛️ SDD-Parallel — Arquitectura del Sistema (SSOT)

<p align="center">
  <b>🌐 Idioma / Language:</b>
  <a href="../../../ARCHITECTURE.md">English</a> |
  <a href="../zh-CN/ARCHITECTURE.md">简体中文</a> |
  <b>Español</b> |
  <a href="../pt-BR/ARCHITECTURE.md">Português (BR)</a> |
  <a href="../ja/ARCHITECTURE.md">日本語</a> |
  <a href="../ko/ARCHITECTURE.md">한국어</a> |
  <a href="../ru/ARCHITECTURE.md">Русский</a>
</p>

**Versión:** 0.2.3  
**Estado:** Columna Arquitectónica Aprobada (SSOT)

---

## 1. Visión General de Módulos Arquitectónicos

El sistema `sdd-parallel` está estructurado en tres subsistemas débilmente acoplados y orquestados mediante la representación canónica en grafo de **TaskNode** (`src/sdd_parallel/models.py`):

```mermaid
flowchart LR
    subgraph Adapters["Subsistema 1: Adaptadores Polimórficos de Kits (SDDAdapterProtocol)"]
        A1["Adaptador BMAD\n(v6 sprint-status.yaml & v7 initiative tickets.toml)"]
        A2["Adaptador Spec Kit\n(.specify/specs/*/tasks.md + extensión oficial)"]
        A3["Adaptador GSD\n(.planning/phases/*-PLAN.md + STATE.md)"]
        A4["Adaptador OpenSpec\n(openspec/changes/*/tasks.md + encabezados v1.16+)"]
        A5["Adaptador Beads\n(.beads/issues.jsonl + sincronización BD dolt)"]
        A6["Custom Manifest Adapter\n(.parallel/custom-kit.yaml)"]
    end

    subgraph Engine["Subsistema 2: Motor DAG Hexagonal y Solucionador de Conflictos"]
        E1["ASTHotspotScanner\n(Heurística de 3 Pasadas y Symbol Linking)"]
        E2["CRGSidecarAdapter\n(code-review-graph v2.3.9 Weighted Call-Graph WAL)"]
        E3["BSPWaveScheduler\n(Greedy First-Fit WavePlan, K-Tracks, Checkpoints)"]
    end

    subgraph Actuation["Subsistema 3: Aprovisionador de Track Slot, WaveRunner y Barrier Checkpoint"]
        W1["prepare / claim-track / WaveRunner\n(Track Slot track-<id> + In-Place Reset)"]
        W2["Scope Guard de Tres Capas\n(PreToolUse + Terminal Guard + OS chmod a-w)"]
        W3["Barrier Checkpoint (verify-wave / merge)\n(Pre-Merge AST Diff Gate + Monotonic Status Merger + Checkpoint Quality Gate)"]
    end

    Adapters --> E1 & E2
    E1 & E2 --> E3
    E3 --> W1
    W1 --> W2 --> W3
```

### 1.1. Arquitectura Hexagonal de Adaptadores y `SDDAdapterProtocol`

Siguiendo la Arquitectura Hexagonal (Puertos y Adaptadores), el núcleo de `sdd-parallel` interactúa con todos los marcos **SDD Kit** exclusivamente a través del contrato estrictamente tipado `SDDAdapterProtocol` del **Kit Adapter** (`src/sdd_parallel/adapters/__init__.py`). El motor central no contiene rutas de dominio codificadas de forma rígida ni ramificaciones específicas por kit:

```python
class SDDAdapterProtocol(Protocol):
    """Common adapter contract across all SDD kits."""

    kit_id: str

    def __init__(self, repo_root: Path) -> None: ...

    def detect(self) -> bool:
        """Detect presence markers for this SDD framework in the repository."""
        ...

    def load_tasks(
        self,
        include_done: bool = False,
        plan_source: str = "auto",
    ) -> list[TaskNode]:
        """Parse roadmap/backlog artifacts into canonical TaskNode models."""
        ...

    def reset_tasks_status(
        self,
        task_ids: Sequence[str],
        target_status: str = "ready-for-dev",
    ) -> None:
        """Polymorphically revert TaskStatus upon transactional LIFO Wave Rollback."""
        ...

    def cleanup_wave_artifacts(
        self,
        wave_id: int,
        task_ids: Sequence[str],
    ) -> None:
        """Clean temporary generated specifications and artifacts for a Wave."""
        ...

    def check_wave_zero_blockers(self, wave: Wave | None = None) -> list[str]:
        """Verify framework-specific Wave 0 prerequisites (Clean Git, compiled contexts, checklists)."""
        ...

    def check_preflight_context_gate(self, wave: Wave) -> list[str]:
        """Verify pre-compiled Epic context files before parallel WaveTrack spawn."""
        ...

    def get_allowed_write_globs(self, track: WaveTrack) -> list[str]:
        """Return framework metadata globs permitted for modification in the Track Slot."""
        ...

    def get_forbidden_files(self, wave: Wave, track: WaveTrack) -> dict[str, str]:
        """Map framework-specific Protected Contract files and immutable specifications."""
        ...

    def get_track_env_vars(self, track: WaveTrack) -> dict[str, str]:
        """Return kit-specific environment variables injected into WaveTrack execution."""
        ...

    def prepare_worktree_overlay(self, worktree_path: Path, track: WaveTrack) -> list[str]:
        """Inject kit-specific overlay files into the Track Slot and return git exclude entries."""
        ...

    def verify_track_spec_scope(
        self,
        worktree_path: Path,
        track: WaveTrack,
        forbidden_files: dict[str, str],
    ) -> list[str]:
        """Verify spec-level scope constraints inside the Track Slot before merge."""
        ...

    def render_worker_command(self, track: WaveTrack) -> str:
        """Render native CLI command for Track Worker run-guide and Autopilot modes."""
        ...

    def default_artifacts_dir(self) -> Path:
        """Return default output directory for generated WavePlan and report artifacts."""
        ...

    def get_status_files(self) -> list[str]:
        """Return relative paths to Status Tracker files reconciled via Monotonic Status Merger."""
        ...

    def get_change_worktree(self, change_id: str) -> Path | None:
        """Return existing framework-assigned Track Slot path for change_id, if any."""
        ...

    def update_state_on_merge(
        self,
        wave_number: int,
        merged_task_ids: Sequence[str],
    ) -> Path | None:
        """Synchronize framework state/DB after Wave K Barrier Checkpoint integration."""
        ...
```

### 1.2. Matriz de Responsabilidades: Motor Central Agnóstico vs **Kit Adapter** Polimórfico

La frontera arquitectónica aísla limpiamente el análisis de cada **SDD Kit** del control universal de concurrencia:

| Etapa del Pipeline / Responsabilidad | Subsistema Responsable | Rol Arquitectónico y Mecanismos |
| :--- | :---: | :--- |
| **Análisis de Artefactos y Conversión a `TaskNode`** | **Kit Adapter** | Analiza formatos de **SDD Kit** (YAML, listas de verificación Markdown, JSONL, TOML). Convierte elementos en objetos canónicos **TaskNode** (`write_files`, `read_files`, `depends_on`). |
| **Bloqueadores de Wave 0 y Compuertas Pre-Flight** | **Kit Adapter** | Aplica compuertas de preparación específicas del kit (`check_wave_zero_blockers`, `check_preflight_context_gate`): estado Git limpio, archivos de contexto **Epic** en BMAD, higiene de listas de verificación en Spec Kit. |
| **Clasificación AST de `FileRole` y `Symbol Linking`** | `Core Engine` | Analizador estático de 3 pasadas (`ASTHotspotScanner`) que clasifica archivos **Spine File**, **Additive Registry** y **Standard Module** y vincula símbolos en **Write Surface** / **Impact Radius**. |
| **`Impact Radius` Semántico** | `Core Engine` | Calcula el **Impact Radius** ponderado del grafo de llamadas ($W_A \cap I_B$) usando `CRGSidecarAdapter` (`code-review-graph v2.3.9` WAL). |
| **Particionamiento de `WavePlan` (Planificador BSP)** | `Core Engine` | `BSPWaveScheduler` determinista voraz `First-Fit` que asigna unidades **WaveTrack** libres de conflictos por **Wave**, garantizando cobertura del 100 % de **TaskNode** y aciclicidad de Kahn. |
| **Aprovisionamiento de `Track Slot`** | `Core Engine` + **Kit Adapter** | El núcleo aprovisiona directorios permanentes **Track Slot** (`track-<id>`) y permisos de SO (`chmod a-w`). **Kit Adapter** suministra `get_allowed_write_globs()` y `get_forbidden_files()`. |
| **Instrucciones de Lanzamiento de `Track Worker`** | **Kit Adapter** | Genera comandos nativos de trabajador (`/speckit.implement`, `/gsd-execute-phase`, `/openspec-apply`, `bd update`, `/bmad-build` o plantilla `worker_command` personalizada). |
| **`Scope Guard` de Tres Capas** | `Core Engine` | Aplica el hook `PreToolUse`, interceptación de comandos Terminal Guard (`Bash`, `run_command`) y bloqueos de solo lectura del SO frente a **LockManifest**. |
| **Ejecución `WaveRunner` Depth-0** | `Core Engine` | Ejecuta procesos **WaveTrack** de forma concurrente (`SingleShotExecutionPolicy`, `BoundedCyclicReviewPolicy`) con timeouts de árbol de procesos y correlación en `.tmp/runner-session.json`. |
| **`Monotonic Status Merger`** | **Kit Adapter** + `Core` | El núcleo orquesta la fusión Git en barrera; el reconciliador especializado de semirretículo (`status_merger.py`) fusiona archivos **Status Tracker** sin marcadores de conflicto. |
| **Co-consistencia Post-Merge de Estado y BD** | **Kit Adapter** + `Core` | `update_state_on_merge()` polimórfico asegura que los motores embebidos (p. ej., Dolt DB de Beads vía `bd import --allow-stale`) y registros monolíticos (`.planning/STATE.md`) se sincronicen inmediatamente después de la fusión de 3 vías. |
| **`LIFO Wave Rollback`** | `Core Engine` + **Kit Adapter** | El núcleo crea una **Safety Backup Branch** (`backup/wave-<K>-before-rollback-*`) y restablece `HEAD`; **Kit Adapter** revierte polimórficamente **TaskStatus** mediante `reset_tasks_status()`. |

### 1.3. Coexistencia Multi-Kit y Guardia de Ambigüedad Fail-Closed

Los repositorios suelen contener artefactos de múltiples marcos **SDD Kit** (por ejemplo, `_bmad-output/` histórico junto con `.specify/` activo de GitHub Spec Kit, o RFCs de OpenSpec junto con fases de implementación de GSD):
1. **Preferencia Explícita:** La opción CLI `--kit <name>` o la clave `"default_kit"` en `.parallel-config.json` / `pyproject.toml` tiene prioridad absoluta.
2. **Guardia de Ambigüedad Fail-Closed (`kit="auto"`):** `get_adapter()` consulta cada **Kit Adapter** detectado mediante `load_tasks(include_done=False)`. Si solo un marco contiene unidades **TaskNode** inacabadas (`len(active_tasks) > 0`), se activa automáticamente; si dos o más marcos contienen simultáneamente unidades **TaskNode** inacabadas, `get_adapter()` falla en modo cerrado lanzando `AmbiguousMultiKitError` (código de salida `1` en CLI) e instruye al operador para pasar `--kit <name>` o configurar `"default_kit"`.
3. **Telemetría de Diagnóstico:** `diagnose_multi_kit_coexistence()` advierte al operador sobre los marcos **SDD Kit** coexistentes sin interrumpir el pipeline una vez resuelto un kit activo.
4. **Perímetro Default-Deny (`LockManifest`):** El aislamiento de escritura dentro de cada **Track Slot** se aplica mediante `allowed_write_globs` de denegación por defecto en `.parallel-lock.json` (restringiendo mutaciones estrictamente a la **Write Surface** del track, `tests/**`, `.tmp/**` y `adapter.get_allowed_write_globs()`), combinado con `forbidden_files` explícitos para los alcances de **WaveTrack** hermanos y artefactos de **Protected Contract**.

---

## 2. Modelo Matemático de Conflictos y Taxonomía de Archivos

Para cada **TaskNode** inacabado $T_i$, el motor evalúa:
- $W(T_i)$ — **Write Surface**: conjunto de archivos que el **TaskNode** crea o muta (`write_files`).
- $R(T_i)$ — **Read Surface**: conjunto de archivos que el **TaskNode** lee o importa como prerrequisitos (`read_files`).
- $I(T_i)$ — **Impact Radius**: vecindario de dependencias ponderadas alrededor de $W(T_i)$, calculado mediante `CRGSidecarAdapter` (`code-review-graph v2.3.9`, método `get_impact_radius_sql` con `resolution="direct"`, `min_impact_score=0.5`, decaimiento $\gamma = 0.7$ a lo largo de aristas `CALLS=1.0`, `INHERITS/IMPLEMENTS/OVERRIDES=0.9`, `TESTED_BY=0.8`, `IMPORTS_FROM=0.7`), opcionalmente enriquecido por referencias de lectura de contexto de **Symbol Linking**.

### 2.1. Tres Clases de `FileRole` en el Código Base

1. **Spine File (`FileRole.SPINE`):**
   - Definiciones de esquemas, especificaciones de contrato (`is_contract_file()`), representaciones intermedias globales y módulos secuenciales de migración/esquema (`SCHEMA_VERSION`, `auto_migrate`, `models.py`/`schema.py`, o $\text{In-Degree} \ge 5$ topológico).
   - **Regla:** Las unidades **TaskNode** que comparten un **Spine File** en su **Write Surface** **nunca se planifican en la misma Wave** y se serializan en una cadena estricta de dependencias (`SPINE_ORDER`).
2. **Additive Registry (`FileRole.ADDITIVE_REGISTRY`):**
   - Puntos de entrada de alto nivel donde las funcionalidades registran comandos o exportaciones independientes (`cli.py` con `@app.command`, `mcp/server.py` con `@mcp.tool`, `__init__.py` con `__all__`).
   - *Invariante Arquitectónica (ADR-0002):* Las utilidades compartidas de formato (`console.py`, `markdown.py`, `egress/`) quedan estrictamente excluidas de la clasificación **Additive Registry** y permanecen como **Standard Module** (`FileRole.STANDARD`).
   - **Regla:** Las unidades **TaskNode** que se intersecan *únicamente* en archivos **Additive Registry** genuinos **pueden ejecutarse concurrentemente** en directorios **Track Slot** separados con guía de solo anexión inyectada en **Track Context** (`.tmp/track-context.md`). Se garantiza reconciliación determinista de 3 vías para artefactos **Status Tracker** (`status_merger.py`). Los archivos **Additive Registry** de Python (`cli.py`, `__init__.py`, `*/mcp/server.py`) se fusionan mediante **AST Registry Merger** (`registry_merger.py`: importaciones disjuntas en cabecera, `__all__` y funciones/comandos de nivel superior ortogonales), con respaldo fail-closed (`None` $\to$ **Partial Barrier Merge**) si se mutan cuerpos de funciones existentes o símbolos en colisión.
3. **Standard Module (`FileRole.STANDARD`):**
   - Módulos regulares de lógica de negocio, adaptadores, presentación y pruebas.
   - **Regla:** Cualquier intersección de **Write Surface** $W(A) \cap W(B) \neq \emptyset$ crea una **Type-1 Collision** a menos que se verifique **Intra-File Function Isolation**: las especificaciones declaran funciones distintas en `shared_function_notes`, y `ASTHotspotScanner.are_functions_isolated()` demuestra que ambas funciones existen y tienen cero aristas de llamada intra-archivo directas o transitivas (`_has_isolated_function_scope`, fallando en modo cerrado ante `UNRESOLVED_CALL`). Los archivos **Standard Module** nunca están exentos de los cálculos de **Impact Radius**.

### 2.2. Pipeline AST Estático de Tres Pasadas, `Symbol Linking` y Extracción de Tokens (`ASTHotspotScanner`)

En cumplimiento de la **Invariante 7 (Arquitectura Anti-Overfitting e Invariant-First)**, los roles de archivo se determinan dinámicamente sin nombres de proyecto codificados de forma rígida (`src/sdd_parallel/ast_scanner.py`):
1. **Pasada 1 (Indexación de Firmas y Símbolos):** Escanea palabras clave de migración (`_SPINE_KEYWORDS = ("SCHEMA_VERSION", "auto_migrate", "_migrate_v")`) $\to$ `has_schema_version`, e indexa clases de nivel superior, funciones y constantes en mayúsculas en `_symbols_to_files`.
2. **Pasada 2 (Grafo de Importaciones e Inspección de Decoradores):** Recorre nodos `Import`/`ImportFrom` para calcular In-Degree (`len(meta.imported_by)`) e inspecciona `decorator_list` en busca de patrones de registro usando pistas de receptor delimitadas por tokens (`_ROUTER_RECEIVER_HINTS` en `@app.command`, `@router.get`, `@mcp.tool`, etc.; `@get`/`@register`/`@command` sin receptor y receptores no-router como `@cache_client.get` permanecen como `FileRole.STANDARD`).
3. **Pasada 3 (Clasificación Determinista `SPINE > ADDITIVE_REGISTRY > STANDARD`):**
   - Pruebas (`tests/`, `test_*.py`, `*_test.py`) $\to$ siempre `STANDARD`.
   - `SPINE`: verificado primero mediante `is_contract_file(rel_path, self.contract_globs)` que coincide con `DEFAULT_CONTRACT_GLOBS` (`**/schemas/**`, `**/schema.py`, `**/models/**`, `**/migrations/**`, `**/versions/**`, `openapi.json`, `openapi.yaml`, `*.proto`), o `has_schema_version == True`, o nombre de archivo en `{"models.py", "schema.py"}`, o centralidad topológica $\text{In-Degree} \ge 5$.
   - **Spine Bucket (Clase C):** `DEFAULT_SPINE_BUCKET_GLOBS` (`**/migrations/**`, `**/versions/**`, `docs/adr/**`) mapeados mediante `extract_spine_bucket()` serializan unidades **TaskNode** concurrentes que crean archivos con distinto nombre dentro del mismo directorio ordenado.
   - `ADDITIVE_REGISTRY`: si `has_registry_decorators == True` $\lor$ nombre de archivo en `{"cli.py", "__init__.py"}` $\lor$ `*/mcp/server.py`.
   - `STANDARD`: todos los módulos restantes.
4. **Symbol Linking (`link_task_symbols` / `link_tasks`, Invariante Context-Read vs Target-Write):**
   - Resuelve nombres de clases, funciones y constantes en mayúsculas referenciados en el título, descripción y notas de un **TaskNode** a rutas de archivo del repositorio sin inspeccionar `FileRole`.
   - Si la **Write Surface** (`write_files`) del **TaskNode** está inicialmente vacía (especificación basada solo en símbolos), los archivos resueltos pueblan `write_files` (priorizando primero los símbolos del título).
   - Si `write_files` ya no está vacía, los símbolos referenciados adicionalmente en otros archivos se tratan como dependencias Context-Read y se añaden estrictamente a **Impact Radius** (`impact_files`), preservando las comprobaciones de **Type-2 Collision** ($W_A \cap I_B \neq \emptyset$) sin provocar falsas serializaciones de **Spine File**.
5. **Extracción de Namespace Tokens (Clase D):** `extract_namespace_tokens()` extrae banderas CLI normalizadas (`ns:CLI:--flag`), variables de entorno (`ns:ENV:VAR`) y rutas HTTP (`ns:ROUTE:METHOD /path`) desde las descripciones de tareas (filtrando secciones de solo lectura y cláusulas negadas) para detectar riesgos de **Type-2 Collision** entre archivos.
6. **Frontera Políglota:** El análisis AST integrado sin dependencias (`ast_scanner.py`, `registry_merger.py`) apunta nativamente a Python; para repositorios JS/TS, Go, Rust y Java, la planificación y la seguridad de barrera dependen de `code-review-graph` (Tree-sitter), `DEFAULT_CONTRACT_GLOBS`, `DEPENDENCY_DRIFT` y **Partial Barrier Merge**.

### 2.3. Tipos de Aristas del Grafo de Conflictos (`ConflictEdge`)

1. **`EXPLICIT_DEP` (Arista Dirigida $A \to B$):** Dependencia explícita declarada en la hoja de ruta o requisito de flujo de datos. La tarea $B$ se ejecuta en la wave $\text{wave}(B) > \text{wave}(A)$.
2. **`SPINE_ORDER` (Arista Dirigida $A \to B$):** Cadena secuencial que modifica un **Spine File** o comparte un **Spine Bucket** (`extract_spine_bucket()`, Clase C — p. ej., migraciones de base de datos `005_a.sql` vs `005_b.sql`).
3. **`DIRECT_COLLISION` (Arista No Dirigida de **Type-1 Collision** $A \leftrightarrow B$):** $W(A) \cap W(B) \setminus \text{AdditiveRegistries} \neq \emptyset$ fuera de **Intra-File Function Isolation**. Las tareas $A$ y $B$ no pueden compartir una **Wave** ($\text{wave}(A) \neq \text{wave}(B)$).
4. **`SEMANTIC_COLLISION` (Arista No Dirigida de **Type-2 Collision** $A \leftrightarrow B$):** $(W(A) \cap I(B)) \cup (W(B) \cap I(A)) \neq \emptyset$. La tarea $A$ modifica un módulo dentro del **Impact Radius** de la tarea $B$.
5. **`NAMESPACE_COLLISION` (Arista No Dirigida de **Type-2 Collision** $A \leftrightarrow B$, Clase D):** Entradas **Namespace Token** superpuestas (`ns:CLI:*`, `ns:ENV:*`, `ns:ROUTE:*`) entre archivos distintos.

---

## 3. Contratos Clave de Artefactos en Tiempo de Ejecución

### 3.1. Contrato de `Track Context` (`.tmp/track-context.md` y `ACTIVE_TRACK.md`)

Generado por `sdd-parallel prepare --wave K` dentro de cada **Track Slot** e inyectado en el contexto del **Track Worker** (con `ACTIVE_TRACK.md` proporcionando un HUD de IDE oculto mediante `git info/exclude`):

```markdown
# PARALLEL TRACK CONTEXT BOUNDARY (ENFORCED)
- **Wave:** 1 | **Track:** track-a | **Assigned Stories:** 11-2
- **Recommended Model Effort:** high

## 1. Allowed Exclusive Write Scope
- `src/canonical/intervals.py`
- `tests/test_intervals.py`

## 2. Shared Additive Registries (Isolated Append Scope)
- `src/canonical/normalizer.py` (Scope: function `_classify_reads` only)

## 3. Forbidden Files (Locked by Sibling Tracks in Wave 1)
- `src/canonical/manifest.py` (Locked by sibling track-b (story 11-3))
- `src/storage/schema.py` (Locked by Spine Chain invariant)
```

### 3.2. `LockManifest` en Tiempo de Ejecución (`.parallel-lock.json`)

Perímetro de seguridad legible por máquina analizado por los hooks `PreToolUse` de **Scope Guard** para una evaluación de acceso en submilisegundos (el esquema serializado conserva la clave de transmisión `"stories"` por compatibilidad hacia atrás):

```json
{
  "wave_id": 1,
  "track_id": "track-a",
  "stories": ["11-2"],
  "repo_root": "/workspace/project",
  "worktree_root": "/workspace/project/.worktrees/track-a",
  "allowed_write_globs": [
    "src/canonical/intervals.py",
    "src/canonical/normalizer.py",
    "tests/**",
    ".tmp/**"
  ],
  "additive_shared_files": [
    "src/canonical/normalizer.py"
  ],
  "forbidden_files": {
    "src/canonical/manifest.py": "Locked by sibling track-b (story 11-3)",
    "src/storage/schema.py": "Locked by Spine Chain invariant"
  },
  "env_vars": {
    "PORT": "8101"
  }
}
```

---

## 4. Mecanismos Técnicos No Invasivos y Soporte para 6 Kits

### 4.1. Sincronización de Entorno No Invasiva y Cero Contaminación del Worktree

Para garantizar que los procesos **Track Worker** arranquen con `git status --porcelain == ""` en los 6 marcos **SDD Kit**:
1. **Track Context** se escribe en `.tmp/track-context.md` y `ACTIVE_TRACK.md` (con `.tmp/` en `.gitignore` y `ACTIVE_TRACK.md` en `git info/exclude`).
2. **LockManifest** se escribe en `.parallel-lock.json` (ocultado vía `.gitignore` / `git info/exclude`).
3. **Sincronización de Entorno (`sync_environment()`):** Durante `prepare_wave()`, los directorios pesados de dependencias (`.venv`, `node_modules`, `.cache`) y archivos de entorno (`.env`, `.env.local`, `.env.development`) se enlazan o copian desde `repo_root` hacia el **Track Slot** y se añaden a `.git/worktrees/<worktree-name>/info/exclude`.
4. **Overlays de Kit:** Las capas de compatibilidad en tiempo de ejecución específicas de cada marco (como `_bmad/custom/bmad-build.user.toml` para BMAD o la inyección de `SPECIFY_FEATURE` para GitHub Spec Kit) se aíslan mediante `info/exclude`.
5. En los 6 marcos, `git status --porcelain` permanece **100 % limpio**, evitando detenciones por árbol sucio y contaminación por linters sin confirmar.

### 4.2. Validación de Contratos de Wave 0 y Bloqueo de `Protected Contract`

Antes de iniciar la planificación o ejecución de **Wave**, `sdd-parallel` audita la preparación de **Wave 0** y congela los artefactos **Protected Contract** (`get_forbidden_files()`):
- **GitHub Spec Kit:** Valida `.specify/specs/**/tasks.md` y provee el paquete oficial de extensión (`extension.yml` y `commands/`). Bloquea `.specify/memory/constitution.md`, `.specify/feature.json`, `spec.md`, `plan.md` y `data-model.md`.
- **GSD (Get Shit Done):** Ingiere planes de fase `.planning/phases/*-PLAN.md` vía Artifact Hijack, bloqueando `.planning/STATE.md`, `.planning/ROADMAP.md`, `.planning/PROJECT.md` y `.planning/REQUIREMENTS.md`.
- **OpenSpec:** Ingiere propuestas de cambio `openspec/changes/*/tasks.md` soportando almohadillas de cierre CommonMark (`## Title ##`, v1.16.1 `#2205`), bloqueando `openspec/project.md`, `openspec/specs/**`, `openspec/config.yaml`, `.openspec.yaml` y directorios de cambio hermanos.
- **Beads:** Analiza `.beads/issues.jsonl` (o `beads.jsonl`), bloqueando `.beads/config.yaml`, con sincronización automatizada de Dolt DB al fusionar mediante `bd import --allow-stale`.
- **BMAD Method:** Soporta artefactos heredados v6 y árboles nativos de iniciativa v7 (`tickets.toml`, `story-*-plan.md`, mapeo de estado `built` a `REVIEW`); las compuertas **Wave 0** / pre-flight validan el archivo compilado `epic-<N>-context.md` en v6 o la inmutabilidad de `tickets.toml` en v7.
- **Custom SDD Manifest:** Ingiere manifiestos declarativos `.parallel/custom-kit.yaml` inicializados mediante `sdd-parallel init-custom`, bloqueando las rutas declaradas en `forbidden_files`.

### 4.3. Cálculo Semántico de `Impact Radius` vía `CRGSidecarAdapter`

Para capturar riesgos de **Type-2 Collision** sin desestabilizar entornos de desarrollo:
1. **Anclaje en Raíz del Repositorio Principal:** `CRGSidecarAdapter` inicializa `code-review-graph v2.3.9` con `main_repo_root`, traduciendo rutas relativas de worktree para evitar `GraphRootMismatchError`.
2. **Compatibilidad con Modo WAL:** Debido a que `get_impact_radius_sql` crea tablas temporales (`CREATE TEMP TABLE _impact_seeds`), las conexiones operan en modo SQLite WAL estándar desde el proceso del repositorio principal (`.code-review-graph/graph.db`).
3. **Supresión de Ruido Tree-Sitter:** Las consultas imponen `resolution="direct"` y `min_impact_score=0.5`, filtrando llamadas polimórficas a métodos no resueltas.

### 4.4. `Monotonic Status Merger` Polimórfico

En las fusiones de **Barrier Checkpoint** (`sdd-parallel merge --wave K`), la progresión de **Status Tracker** se reconcilia deterministamente entre marcos (`status_merger.py` vía `get_status_merger()`):
1. **BMAD (`sprint-status.yaml`, `stories.yaml`, `story-*-plan.md`):** Semirretículo de rango monotónico:
   $$\text{Rank}: \quad \texttt{backlog} (0) < \texttt{ready-for-dev} (1) < \texttt{in-progress} (2) < \texttt{review / built} (3) < \texttt{done / dropped} (4)$$
   Selecciona $\max(\text{rank}(base), \text{rank}(ours), \text{rank}(theirs))$ preservando estilo y comentarios YAML; `merge_markdown_ticket_status()` reconcilia campos `status:` en frontmatter Markdown.
2. **GitHub Spec Kit y OpenSpec (Listas de Verificación Markdown `tasks.md`):** `merge_markdown_task_checklists(base, ours, theirs)` reconcilia elementos que coinciden con `- [ ] <id>: <desc>` o `- [ ] <desc>`. Cualquier rama que marque una tarea completada transiciona el estado final a `[x]` ($\max(\text{todo}, \text{done}) = \text{done}$).
3. **Beads (`.beads/issues.jsonl`):** `merge_beads_issues_jsonl(base, ours, theirs)` procesa registros JSONL en streaming, empareja por `id` y avanza monotónicamente el estado del issue (`open < in-progress < closed`).
4. **Commit Post-Merge de GSD:** Sintetiza las tareas de fase completadas mediante `update_state_on_merge()` y registra el estado de fase actualizado en `.planning/STATE.md`.
5. **Custom Manifest:** `status_ranks` en `.parallel/custom-kit.yaml` mapea cadenas de estado personalizadas a valores canónicos de **TaskStatus** durante `CustomManifestAdapter.load_tasks()`; en el **Barrier Checkpoint**, `get_status_merger()` selecciona el fusionador de 3 vías adecuado según ruta/extensión del archivo (YAML `sprint-status`, Markdown `tasks.md` / archivos de ticket o Beads `.jsonl`) sin leer directamente `custom-kit.yaml`.
6. **Protección BOM UTF-8 (`utf-8-sig`):** Toda la E/S de **Status Tracker** y archivos de configuración utiliza codificación `utf-8-sig`, neutralizando marcadores BOM invisibles de Windows PowerShell (`\ufeff`).

### 4.5. Directorios Fijos `Track Slot` (`track-<id>`) y Reinicio In-Place (Huella $O(1)$, ADR-0003)

En lugar de recrear directorios en el sistema de archivos por cada **Wave**, el orquestador aprovisiona un grupo fijo de $K = \text{max\_tracks}$ directorios **Track Slot** permanentes (`track-a`, `track-b`, ..., `track-<id>`):
- **Distribución por Defecto (`layout="local"`):** Los slots se aprovisionan dentro del repositorio en `.worktrees/<track_id>`. Pasar `--antigravity-layout` ubica los slots en `~/.gemini/antigravity/worktrees/<Project>/<track_id>` con punteros junction/symlink en `.worktrees/<track_id>`.
- **Guardia de Worktree Git 2.48:** El aprovisionamiento de slots impone estrictamente `git -c worktree.useRelativePaths=false worktree add ...` con rutas absolutas resueltas, evitando que Git 2.48+ inyecte `extensions.relativeWorktrees` en `.git/config` para contenedores con Git `< 2.48`.
- **Reinicio In-Place:** Al transicionar entre pasos de **Wave**, los directorios permanecen en disco, eliminando errores `Missing Folder` en las ventanas del IDE. Cada **Track Slot** reasigna atómicamente su **Track Branch** mediante:
  ```powershell
  git checkout -B parallel/<track_id> <resolved_base> ; git clean -fd
  ```

### 4.6. `Scope Guard` de Defensa en Profundidad de Tres Capas y `Scope Escalation`

1. **Capa 1 (Hook PreToolUse y Sandbox de Claude Code):** Intercepta herramientas de mutación de archivos (`write_to_file`, `replace_file_content`, `multi_replace_file_content`, `write_file`, `edit_file`, `Write`, `Edit`, `MultiEdit`, `NotebookEdit`) y ejecutores de comandos frente a `.parallel-lock.json` (`blast_radius_guard.py`). Aprovisiona automáticamente `.claude/settings.local.json` con `"permissions": {"blockWritesOutsideWorkingDirectories": true}` (ocultado vía `info/exclude`).
2. **Capa 2 (Terminal Guard):** Intercepta herramientas de ejecución de shell (`Bash`, `bash`, `run_command`, `execute_command`, `cmd`, `powershell`, `terminal`, `Terminal`) y bloquea intentos de evasión de escritura (`>`, `>>`, `sed -i`, `rm`, `mv`, `cp`, `tee`, `Set-Content`, `Out-File`, patrones `python open`) dirigidos a `forbidden_files` o rutas fuera de `allowed_write_globs`.
3. **Capa 3 (Bloqueos de Solo Lectura del SO):** Aplica permisos del sistema de archivos (`chmod a-w`) a `forbidden_files` combinados con `git config core.fileMode false` (los permisos del SO permanecen invisibles para Git, manteniendo un estado limpio).
4. **Protocolo Dinámico de `Scope Escalation`:** Cuando el hook `PreToolUse` por stdin deniega una mutación (`record_escalation=True`), `record_scope_escalation()` registra la solicitud en `<worktree>/.tmp/scope-escalation.json`. En `verify-wave`, `check_scope_escalations()` recopila las solicitudes pendientes, `defer_escalated_task()` añade los archivos solicitados a la **Write Surface** del **TaskNode** (`ESCALATED_DEFERRED`), retira la tarea escalada de la **Wave** actual, replanifica el trabajo restante mediante `BSPWaveScheduler.reschedule_remaining_waves()` y persiste el historial de auditoría en `.parallel/escalations.json`.
5. **Compuerta de Verificación (`verify_wave`):** Inspección multi-commit que audita `git diff $(git merge-base HEAD HEAD_track)...HEAD` antes de la fusión.

### 4.7. Motor de `Wave Abort` y `LIFO Wave Rollback`

- **`abort-wave --wave K` (**Wave Abort**):** Con `fixed_slots=True` por defecto, restablece in-place las ramas de **Track Slot** (`parallel/track-*`) al `HEAD` del repositorio sin tocar `master`; con `--dynamic-worktrees`, elimina directorios efímeros y borra las ramas `parallel/wave-*`. Limpia archivos obsoletos `.parallel/wave-plan.json` y `.parallel/barrier-feedback-*.json`.
- **`rollback-wave --wave K [--save-backup]` (**LIFO Wave Rollback**):**
  - Impone estrictamente el orden LIFO frente a `.parallel/state.json` (solo puede revertirse la última **Wave** fusionada; en caso contrario lanza `LIFORollbackViolationError`).
  - Crea una **Safety Backup Branch** inmutable `backup/wave-<K>-before-rollback-<timestamp>`.
  - Restablece atómicamente `master` al commit previo a la fusión (`--to-commit` o `pre_merge_head` registrado).
  - Revierte polimórficamente **TaskStatus** (`reset_tasks_status`) en las 6 implementaciones de **Kit Adapter** y limpia los artefactos de la wave (`cleanup_wave_artifacts`).

### 4.8. `Pre-Merge AST Diff Gate`, `Checkpoint Quality Gate` y `Partial Barrier Merge`

- **Resolvedor Universal de Compuertas (`resolve_checkpoint_gates`):**
  1. *Prioridad 1:* `.parallel-config.json` (`checkpoint_gates: [...]`).
  2. *Prioridad 2:* `pyproject.toml` (`[tool.sdd-parallel].checkpoint_gates`).
  3. *Prioridad 3:* Detección automática del stack (Python `pytest/ruff/mypy`, Node/TS `npm test`, Rust `cargo test`, Go `go test ./...`).
- **Resiliencia ante Suites Vacías (`_is_no_tests_collected`):** El código de salida 5 en pytest (`NO_TESTS_COLLECTED`) o `"no test files found"` no falla la fusión a menos que se habilite `--strict-gates`.
- **Pre-Merge AST Diff Gate (`ast_diff_gate.py`):** Se ejecuta dentro de `WorktreeManager.verify_wave()` sobre `>= 2` directorios **Track Slot** activos antes de `git merge`. Detecta ciclos virtuales de importación entre tracks (Tarjan SCC, Clase G), deriva de firmas/valores por defecto/constantes frente a `merge-base` (Clases A/B), duplicación de nuevas funciones auxiliares mediante shingles AST normalizados (Jaccard $\ge 0.75$, Clase F) y ediciones concurrentes de manifiestos/lockfiles de dependencias (Clase H). Siempre que ocurren hallazgos AST `ERROR`, `verify_wave()` invoca **incondicionalmente** `_record_track_barrier_nack()` para crear una **Safety Backup Branch** y emitir **Barrier Feedback** (`.parallel/barrier-feedback-<story_id>.json` y `<worktree>/.tmp/barrier-feedback.json`); pasar `--defer-ast-violations` además replanifica el **WaveTrack** infractor hacia una **Wave** posterior mediante `defer_escalated_task()` y registra `.parallel/escalations.json`.
- **Partial Barrier Merge (Por Defecto) y Reversión Atómica Estricta (`--no-partial-merge`):** El CLI `sdd-parallel merge --wave K` usa por defecto `partial_merge=True` (ordenado por centralidad de `TaskStructuralSignals` vía `_track_merge_priority()`): los commits saludables de **Track Branch** aterrizan incrementalmente sobre un `master` limpio, mientras que las unidades **WaveTrack** en conflicto o que fallan las compuertas se aíslan mediante **Culprit Bisection** determinista (`_isolate_culprit_tracks_by_bisection()`), se preservan en una **Safety Backup Branch** (`backup/wave-<K>-<track>-failed-<ts>`), se registran como **Barrier Feedback** y se replanifican mediante `BSPWaveScheduler.reschedule_remaining_waves()`. Pasar `--no-partial-merge` impone una reversión transaccional estricta todo-o-nada (`git merge --abort` + `git reset --hard pre_merge_head`).

### 4.9. Demostración Autónoma Offline Merge-Bomb (`sdd-parallel demo`)

El comando autónomo `sdd-parallel demo [--kit {bmad,spec-kit,gsd,openspec,beads,custom,all}] [--stage {1,2,3,4}] [--keep-temp]` genera un repositorio efímero y verifica offline la planificación central, el aislamiento, **AST Registry Merger** y la ejecución en vivo de **Checkpoint Quality Gate** sin claves LLM ni acceso a red (`< 5s` por kit):
1. Clasificación AST de `FileRole` (`SPINE`, `ADDITIVE_REGISTRY`, `STANDARD`).
2. Detección de **Type-2 Collision** ($W_{1-2} \cap I_{2-1} \neq \emptyset$) evitando bombas de fusión.
3. Aprovisionamiento de **Track Slot** fijo, aplicación de **Scope Guard** y verificación de estado Git limpio.
4. Fusión **Barrier Checkpoint** y reconciliación monotónica de 3 vías de **Status Tracker**.
5. `--kit all` ejecuta validación secuencial en los 5 kits integrados (`bmad`, `spec-kit`, `gsd`, `openspec`, `beads`) con resumen `5/5 SDD KITS VERIFIED`, mientras que `--kit custom` valida independientemente el escenario sintético de **CustomManifestAdapter**. `--stage 1..4` ejecuta etapas individuales en formato Callout-First.

### 4.10. Referencia Completa de Comandos y Banderas CLI

| Comando | Propósito | Banderas y Opciones Clave |
| :--- | :--- | :--- |
| `plan` | Calcular el DAG de conflictos y generar **WavePlan** | `--repo <path>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--plan-source <auto\|plan\|specs>`, `--include-done`, `--dry-run`, `--output-dir <path>`, `--routing-file <path>` |
| `prepare` | Aprovisionar directorios **Track Slot** y archivos **LockManifest** para la Wave K | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--antigravity-layout`, `--dynamic-worktrees`, `--headless`, `--dry-run`, `--routing-file <path>` |
| `claim-track` | Adjuntar **LockManifest** y **Track Context** a un worktree externo | `--repo <path>`, `--wave <K>`, `--track <id>`, `--worktree <path>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--headless` |
| `run-guide` | Mostrar la guía de operador formateada de **Two-Stage Assisted** para la Wave K | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--antigravity-layout`, `--dynamic-worktrees`, `--routing-file <path>` |
| `verify-wave` | Auditar diffs, cumplimiento de **LockManifest**, **Scope Escalation**, **Pre-Merge AST Diff Gate** y **Run Manifest** | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--defer-ast-violations`, `--dynamic-worktrees` |
| `merge` | Fusión **Barrier Checkpoint** con **AST Registry Merger**, **Monotonic Status Merger**, **Checkpoint Quality Gate**, **Partial Barrier Merge** y **Run Manifest** | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--strict-gates`, `--skip-gates`, `--partial-merge` / `--no-partial-merge`, `--cleanup`, `--dry-run`, `--dynamic-worktrees` |
| `merge-status` | **Monotonic Status Merger** polimórfico autónomo (`sprint-status.yaml`, `tasks.md`, `issues.jsonl`) | `--base <file>`, `--ours <file>`, `--theirs <file>`, `--out <file>` |
| `check-lock` | Inspeccionar permiso de modificación de archivos vía hook activo de **Scope Guard** | `--file <path>`, `--tool <name>` (devuelve JSON formateado con `indent=2`) |
| `install-plugin` | Empaquetar e instalar plugin portable de Antigravity | `--target-dir <path>` (por defecto `~/.gemini/config/plugins/sdd-parallel`) |
| `init-custom` | Asistente de incorporación para generar `.parallel/custom-kit.yaml` | `--repo <path>`, `--specs-dir <dir>`, `--format <markdown\|yaml>`, `--test-cmd <cmd>`, `--non-interactive`, `--dry-run` |
| `autopilot` | Generar o ejecutar comandos `WaveRunner` Depth-0 para la Wave K | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--harness <antigravity\|claude-code\|codex>`, `--antigravity-layout`, `--execute`, `--routing-file <path>`, `--timeout <sec>`, `--auto-merge`, `--policy <single-shot\|cyclic-review>`, `--max-iterations <N>` |
| `abort-wave` | Ejecutar **Wave Abort** antes de la fusión; restablecer slots fijos a `HEAD` (o borrar ramas dinámicas) | `--repo <path>`, `--wave <K>`, `--dynamic-worktrees` |
| `rollback-wave` | **LIFO Wave Rollback** atómico de wave integrada con **Safety Backup Branch** | `--repo <path>`, `--wave <K>`, `--to-commit <hash>`, `--save-backup` / `--no-backup`, `--kit <auto\|kit>`, `--dynamic-worktrees` |
| `demo` | Ejecutar demostración autónoma offline Merge-Bomb (`< 5s` por kit) | `--kit <bmad\|spec-kit\|gsd\|openspec\|beads\|custom\|all>`, `--stage <1\|2\|3\|4>`, `--keep-temp`, `--scaffold-only`, `--output-dir <path>` |
| `bench` | Ejecutar backtest retrospectivo contra el modelo estático de conflictos **TaskNode** en historial git o demo | `--repo <path>`, `--since <rev>`, `--until <rev>`, `--demo`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--format <text\|json>`, `--output-file <path>` |
| `inspect` | Generar y visualizar Wave Inspector HTML autónomo offline | `--repo <path>`, `--plan <path>`, `--output <path>`, `--open`, `--kit <auto\|kit>` |

### 4.11. Puertos Externos de Cintura Estrecha, `TaskStructuralSignals` y `Run Manifest` (ADR-0009)

De acuerdo con `ADR-0009`, `sdd-parallel` impone límites estrictos de cintura estrecha (narrow-waist) entre el núcleo determinista y los sistemas externos de enrutamiento u observabilidad:
1. **Cero LLM y Cero Sobrecarga FinOps en el Núcleo:** El núcleo no contiene tablas de precios de modelos, fórmulas de costo de tokens en USD ni clientes de red de telemetría. Los sistemas externos de observabilidad consumen transcripciones nativas del harness de forma independiente y las correlacionan mediante **Run Manifest**.
2. **`TaskStructuralSignals` de Salida:** Cada **TaskNode** en `wave-plan.json` exporta métricas deterministas de complejidad estática (`files_count`, `max_fan_in`, `touches_spine`, `ast_loc`, `conflict_degree`) calculadas por `BSPWaveScheduler.compute_structural_signals()`, que los sistemas externos de enrutamiento usan para calcular planificaciones o selecciones de modelo.
3. **`Routing Override` de Entrada (`--routing-file`):** Sistemas externos de enrutamiento u operadores suministran anulaciones por **TaskNode** `(effort, model, execution_mode)` mediante `--routing-file <routing-overrides.json>`, cargadas y validadas por `load_routing_overrides()` y aplicadas mediante `apply_routing_overrides()`, reemplazando el respaldo por defecto **EffortTier** sin incrustar enrutadores ML en el núcleo.
4. **`Run Manifest` de Salida:** En `verify-wave`, `merge` y `autopilot --execute` (estrictamente antes del reinicio de **Track Slot**), `harvest_wave_manifest()` registra `.parallel/wave-<K>-manifest.json` y `.parallel/run-manifest.json`, capturando SHAs de commit, archivos modificados, entradas **ConflictEdge** prevenidas (`PreventedConflictEntry`) y metadatos de sesión del ejecutor **Track Worker** (`session_id`, marcas de tiempo, duración).

### 4.12. Subsistema `WaveRunner` Depth-0 y `TrackExecutionPolicy` (`src/sdd_parallel/runner.py`)

Cuando se invoca `sdd-parallel autopilot --execute`, la ejecución pasa por `WaveRunner` (`src/sdd_parallel/runner.py`):
1. **Pre-Flight de Harness y Ejecución Concurrente:** `WaveRunner.run_wave()` comprueba que el CLI del harness objetivo (`agy`, `claude` o `codex`) esté en `PATH` (cuando no se inyecta un `invoker` personalizado), construye `TrackExecutionContext` por cada **WaveTrack** (incluyendo `CLAUDE_CODE_SUBAGENT_EFFORT` para Claude Code) y ejecuta los tracks concurrentemente mediante `ThreadPoolExecutor` hasta una barrera global.
2. **Aplicación de Timeout de Árbol de Procesos (`_run_harness_subprocess`):** Cada subproceso se ejecuta en un grupo de procesos aislado (`CREATE_NEW_PROCESS_GROUP` en Windows; `start_new_session=True` en POSIX). Al expirar `timeout_seconds`, se termina todo el árbol de procesos (`taskkill /F /T /PID` en Windows; `os.killpg(..., SIGKILL)` en POSIX), devolviendo el estado `"TIMED_OUT"` con código de salida `124`.
3. **Artefacto de Correlación de Sesión (`.tmp/runner-session.json`):** Ambas políticas escriben `.tmp/runner-session.json` dentro de cada **Track Slot** (`session_id`, `harness`, `started_at`, `finished_at`, `duration_seconds`, `exit_code`, `policy`, `iterations_used`), que `harvest_wave_manifest()` captura en el **Run Manifest**.
4. **Implementaciones Conectables de `TrackExecutionPolicy`:**
   - `SingleShotExecutionPolicy` (`--policy single-shot`, por defecto): Invoca el **Track Worker** una vez mediante `_create_default_invoker` (`agy -p`, `claude -p` o `codex exec`) usando el modelo de **Routing Override** o `AutopilotLauncher.resolve_model_for_effort()`.
   - `BoundedCyclicReviewPolicy` (`--policy cyclic-review`): Implementa un bucle iterativo de convergencia `PreFlightGate -> Executor <-> Reviewer` acotado por `max_iterations` y `max_preflight_bounces` (reintentos sin consumo de presupuesto ante fallos de comando preflight), usando `IterationDirective` y `ReviewVerdict`, cambiando a modo `"SUBTRACTIVE"` ante divergencia `"WHACK_A_MOLE"` / `"ADDITIVE_BLOAT"` y escribiendo `.tmp/exhaustion-triage.json` al agotarse el presupuesto. Falla en modo cerrado cuando `reviewer_fn` es `None` (la conexión CLI del revisor aún no está configurada).
5. **Integración Auto-Merge (`--auto-merge`):** Después de recolectar el **Run Manifest**, `WaveRunner.run_wave(..., auto_merge=True)` ejecuta `verify_wave()` y `merge_wave(..., partial_merge=partial_merge)`, devolviendo `WaveRunSummary` con `merged_tracks`, `rejected_tracks` y `backup_branches`.

---

## 5. Modelos de Ejecución de Wave en Paralelo en Google Antigravity y Agentes de IA

Aunque plataformas modernas como Google Antigravity soportan anidamiento de subagentes hasta 10 niveles, las APIs de subagentes carecen de vinculación determinista de directorio **Track Slot** (`cwd`) e inflan la ventana de contexto del orquestador. Ejecutar procesos **Track Worker** como **procesos `Depth 0` independientes dentro de directorios `Track Slot` aislados** preserva todo el presupuesto de profundidad de subagentes para flujos internos de **SDD Kit** manteniendo una independencia total del harness. Dos modelos operativos soportados implementan esta arquitectura:

### 5.1. Modo A: `Two-Stage Assisted & Interactive Checkpoints` (Por Defecto Recomendado)

Flujo de trabajo asistido con intervención humana mediante puntos de control interactivos:
1. **Punto de Control 1 (Confirmación del Plan):** El orquestador construye el **WavePlan**, muestra las asignaciones de **WaveTrack** y solicita la aprobación del operador.
2. **Punto de Control 2 (Ejecución de Tracks):**
   - El orquestador aprovisiona directorios **Track Slot** permanentes `track-a`, `track-b`, ..., `track-<id>` ($K = \text{max\_tracks}$) y genera `sdd-parallel run-guide`.
   - El operador abre los slots activos en Antigravity IDE / Desktop v2 y lanza los comandos nativos de **Track Worker** en `Depth 0`:
     - **GitHub Spec Kit:** `/speckit.implement <task-id>`
     - **GSD:** `/gsd-execute-phase <phase-num>`
     - **OpenSpec:** `/openspec-apply <task-id>`
     - **Beads:** `bd update <task-id> --status in-progress`
     - **BMAD:** `/bmad-build <task-id>`
     - **Custom SDD Manifest:** plantilla `worker_command` configurada (por defecto `/custom-implement <task-id>`)
   - Los directorios **Track Slot** permanentes evitan la contaminación de directorios (huella $O(1)$) y eliminan errores de interfaz `Missing Folder`.
3. **Punto de Control 3 (`Barrier Checkpoint`):** En la sesión del orquestador, `sdd-parallel merge --wave K --cleanup` integra los commits de **Track Branch**, valida **LockManifest**, ejecuta comprobaciones de **Checkpoint Quality Gate** y reconcilia los archivos **Status Tracker**.

### 5.2. Modo B: `Multi-Window Autopilot` (Automatización Objetivo)

Orquestación automatizada sin escritura manual en CLI:
1. El orquestador aprovisiona worktrees **Track Slot** permanentes (`track-<id>`).
2. `AutopilotLauncher` (`src/sdd_parallel/autopilot.py`) construye comandos de lanzamiento para el harness objetivo (`antigravity`, `claude-code`, `codex`) usando selecciones de **Routing Override** o **EffortTier** por defecto (`high` / `medium` / `low`).
3. Con `--execute`, `WaveRunner` (`src/sdd_parallel/runner.py`) ejecuta la `TrackExecutionPolicy` configurada concurrentemente en los directorios **Track Slot**, recopila `.tmp/runner-session.json` y los hechos de **Run Manifest**, y opcionalmente ejecuta `--auto-merge`.

### 5.3. Modo C: `In-Session Flat Dispatch` (Obsoleto / Solo Respaldo de Emergencia)

Despachar subagentes dentro de una única sesión de chat está **OBSOLETO / SOLO RESPALDO**. Se reserva estrictamente para entornos restringidos donde la ejecución en IDE multi-ventana o CLI externo es imposible, asumiendo la ausencia de aislamiento de directorio **Track Slot** (`CWD`) y el agotamiento de la ventana de contexto en sesiones padre de larga duración.

---

## 6. Mapeo de Dominio a Implementación

Cada término canónico definido en [`GLOSSARY.md`](GLOSSARY.md) se mapea de forma determinista a símbolos de código, artefactos en tiempo de ejecución o especificaciones planificadas de Epoch II:

| # | Término Canónico | Módulo / Símbolo(s) | Artefacto en Disco / Wire / CLI | Estado |
| :-: | :--- | :--- | :--- | :--- |
| 1 | **SDD Kit** | `adapters/__init__.py` (`ADAPTER_REGISTRY`, `detect_sdd_kits`, `AmbiguousMultiKitError`, `diagnose_multi_kit_coexistence`, `get_adapter`); `models.py` (`WavePlan.sdd_kit`) | `.parallel-config.json` (`default_kit`), CLI `--kit` | `Implemented` |
| 2 | **Kit Adapter** | `adapters/__init__.py` (`SDDAdapterProtocol`); `adapters/{bmad,spec_kit,gsd_hijack,openspec,beads,custom}.py` | `_bmad-output/`, `.specify/`, `.planning/`, `openspec/`, `.beads/`, `.parallel/custom-kit.yaml`; `init-custom` | `Implemented` |
| 3 | **Epic** | `models.py` (`TaskNode.epic_id`); `adapters/bmad.py` (`get_epics_for_wave`, `check_epic_contexts`, `check_preflight_context_gate`) | `epic-<N>-context.md`, `wave-plan.json` (`tasks[].epic_id`) | `Implemented` |
| 4 | **TaskNode** | `models.py` (`TaskNode`) | `wave-plan.json` (`tasks[]`), `execution-plan-parallel.md` | `Implemented` |
| 5 | **TaskStatus** | `models.py` (`TaskStatus`, `rank`, `from_raw`); `status_merger.py` (`_beads_status_rank`) | `wave-plan.json` (`status`), `.parallel/escalations.json` | `Implemented` |
| 6 | **Write Surface** | `models.py` (`TaskNode.write_files`, `WaveTrack.exclusive_write_files`, `additive_shared_files`) | `wave-plan.json` (`write_files`), `.tmp/track-context.md`, `.parallel-lock.json` (`allowed_write_globs`) | `Implemented` |
| 7 | **Read Surface** | `models.py` (`TaskNode.read_files`); `ast_diff_gate.py` (`check_signature_and_default_drift`) | `wave-plan.json` (`tasks[].read_files`) | `Implemented` |
| 8 | **Status Tracker** | `SDDAdapterProtocol.get_status_files`, `reset_tasks_status`; `status_merger.py` (`get_status_merger`) | `sprint-status.yaml`, `stories.yaml`, `tasks.md`, `STATE.md`, `.beads/*.jsonl`; CLI `merge-status` | `Implemented` |
| 9 | **Protected Contract** | `SDDAdapterProtocol.get_forbidden_files`; `worktree.py` (`build_lock_manifest`) | `.parallel-lock.json` (`forbidden_files`), `constitution.md`, `epic-*-context.md`, `tickets.toml`, `ROADMAP.md`, `REQUIREMENTS.md`, `data-model.md`, `.beads/config.yaml` | `Implemented` |
| 10 | **FileRole** | `models.py` (`FileRole`); `ast_scanner.py` (`scan`, `classify_file`); `scheduler.py` (`get_file_role`) | `wave-plan.json` (`spine_files`, `additive_registries`), CLI `demo --stage 1` | `Implemented` |
| 11 | **Spine File** | `models.py` (`FileRole.SPINE`, `DEFAULT_CONTRACT_GLOBS`, `is_contract_file`); `ast_scanner.py` (`_SPINE_KEYWORDS`) | `wave-plan.json` (`spine_files`, `spine_order`), `.parallel-lock.json` | `Implemented` |
| 12 | **Spine Bucket** | `models.py` (`DEFAULT_SPINE_BUCKET_GLOBS`, `extract_spine_bucket`); `scheduler.py` (`build_edges`) | Globs `**/migrations/**`, `**/versions/**`, `docs/adr/**`; `edges[].conflict_type == "spine_order"` | `Implemented` |
| 13 | **Additive Registry** | `models.py` (`FileRole.ADDITIVE_REGISTRY`); `ast_scanner.py` (`_is_registry_decorator`); `registry_merger.py` (`is_python_registry_candidate`) | `wave-plan.json` (`additive_registries`), `.parallel-lock.json` (`additive_shared_files`) | `Implemented` |
| 14 | **Standard Module** | `models.py` (`FileRole.STANDARD`); `ast_scanner.py` (`classify_file`, `_is_test_path`) | `wave-plan.json` (`exclusive_write_files`) | `Implemented` |
| 15 | **Intra-File Function Isolation** | `models.py` (`shared_function_notes`); `ast_scanner.py` (`are_functions_isolated`, `UNRESOLVED_CALL`); `scheduler.py` (`_has_isolated_function_scope`) | `wave-plan.json` (`function_scope_notes`), `.tmp/track-context.md` | `Implemented` |
| 16 | **Symbol Linking** | `ast_scanner.py` (`get_symbol_definitions`, `resolve_symbols_in_text`, `link_task_symbols`, `link_tasks`); `cli.py` (`_compute_repo_plan`) | Enriquece `write_files` (si está vacío) o `impact_files` en `wave-plan.json` | `Implemented` |
| 17 | **Impact Radius** | `models.py` (`TaskNode.impact_files`); `crg_sidecar.py` (`CRGSidecarAdapter.compute_impact_files`); `ast_scanner.py` (`get_importers`) | `.code-review-graph/graph.db` (SQLite WAL), `wave-plan.json` (`impact_files`) | `Implemented` |
| 18 | **Namespace Token** | `models.py` (`TaskNode.namespace_tokens`, `ConflictType.NAMESPACE_COLLISION`); `ast_scanner.py` (`extract_namespace_tokens`) | `wave-plan.json` (`ns:ENV:*`, `ns:CLI:*`, `ns:ROUTE:*`) | `Implemented` |
| 19 | **Type-1 Collision** | `models.py` (`ConflictType.DIRECT_COLLISION`); `scheduler.py` (`build_edges`); `manifest.py` (`extract_prevented_conflicts`) | `wave-plan.json` (`direct_collision`), `.parallel/wave-inspector.html` | `Implemented` |
| 20 | **Type-2 Collision** | `scheduler.py` (`build_edges` A/C/D); `worktree.py` (`compute_track_port` E); `ast_diff_gate.py` (A/B/F/G/H); `benchmark.py` (A–H) | `wave-plan.json`, CLI `plan`, `verify-wave`, `bench --demo`, `demo` | `Implemented` *(B/E/F predictivos en Epoch II)* |
| 21 | **ConflictEdge** | `models.py` (`ConflictEdge`, `ConflictType`); `scheduler.py` (`build_edges`) | `wave-plan.json` (`edges[]`), `.parallel/wave-<K>-manifest.json` | `Implemented` |
| 22 | **Wave 0** | `models.py` (`WavePlan.wave_zero_blockers`); `SDDAdapterProtocol.check_wave_zero_blockers`; `cli.py` (`plan`, `prepare`) | `wave-plan.json` (`wave_zero_blockers[]`), `execution-plan-parallel.md` | `Implemented` |
| 23 | **WavePlan** | `models.py` (`WavePlan`); `scheduler.py` (`BSPWaveScheduler.schedule`, `reschedule_remaining_waves`); `inspector.py` (`inspect_plan`) | `.parallel/wave-plan.json`, `execution-plan-parallel.md`, `.parallel/wave-inspector.html`; CLI `plan`, `inspect` | `Implemented` |
| 24 | **Wave** | `models.py` (`Wave`); `worktree.py` (`prepare_wave`, `verify_wave`, `merge_wave`); `runner.py` (`WaveRunner.run_wave`) | `wave-plan.json` (`waves[]`), CLI `--wave <K>` | `Implemented` |
| 25 | **WaveTrack** | `models.py` (`WaveTrack`); `scheduler.py` (`schedule`, `reschedule_remaining_waves`) | `wave-plan.json` (`waves[].tracks[]`), CLI `claim-track --track` | `Implemented` |
| 26 | **Track Slot** | `worktree.py` (`WorktreeManager`, `worktree_path_for_track`, `_reset_worktree_slot`, `sync_environment`) | `.worktrees/track-<id>` (por defecto) o `~/.gemini/antigravity/worktrees/<Project>/track-<id>` (`--antigravity-layout`); CLI `prepare`, `claim-track` | `Implemented` |
| 27 | **Track Branch** | `worktree.py` (`branch_name_for_track`, `_merge_single_track_branch`); `manifest.py` (`TrackManifestEntry.branch`) | Rama Git `parallel/track-<id>` (o `parallel/wave-<K>-track-<id>` con `--dynamic-worktrees`) | `Implemented` |
| 28 | **Track Worker** | `autopilot.py` (`AutopilotLauncher`); `runner.py` (`WaveRunner`, `_create_default_invoker`, `SingleShotExecutionPolicy`); `cli.py` (`run-guide`, `autopilot`) | CLI Depth-0 (`agy -p`, `claude -p`, `codex exec`), `<worktree>/.tmp/runner-session.json` | `Implemented` |
| 29 | **Track Context** | `worktree.py` (`render_track_context_md`, `inject_track_boundary`) | `<worktree>/.tmp/track-context.md`, `<worktree>/ACTIVE_TRACK.md` (en `info/exclude`) | `Implemented` |
| 30 | **LockManifest** | `models.py` (`LockManifest`); `worktree.py` (`build_lock_manifest`, `compute_track_port`); `hooks/blast_radius_guard.py` (`find_lock_manifest`) | `<worktree>/.parallel-lock.json` (en `info/exclude`), CLI `check-lock` | `Implemented` |
| 31 | **Scope Guard** | `hooks/blast_radius_guard.py` (`HookDecision`, `evaluate_tool_access`, `_evaluate_command_access`); `worktree.py` (`_apply_os_readonly_locks`); `plugin_installer.py` (`configure_claude_settings`) | `hooks.json` (`PreToolUse`), `.claude/settings.local.json`, SO `chmod a-w`; CLI `check-lock`, `install-plugin` | `Implemented` |
| 32 | **Scope Escalation** | `hooks/blast_radius_guard.py` (`record_scope_escalation`); `worktree.py` (`check_scope_escalations`, `defer_escalated_task`); `models.py` (`TaskStatus.ESCALATED_DEFERRED`) | `<worktree>/.tmp/scope-escalation.json`, `.parallel/escalations.json`, `wave-plan.json` replanificado | `Implemented` |
| 33 | **Barrier Checkpoint** | `worktree.py` (`verify_wave`, `merge_wave`, `_apply_adapter_state_on_merge`); `runner.py` (`run_wave(..., auto_merge=True)`) | `.parallel/state.json`, CLI `verify-wave`, `merge`, `autopilot --execute --auto-merge` | `Implemented` |
| 34 | **Pre-Merge AST Diff Gate** | `ast_diff_gate.py` (`run_pre_merge_ast_diff_gate`, `check_virtual_import_cycles`, `check_signature_and_default_drift`, `check_divergent_helper_duplication`, `check_dependency_manifest_collision`) | CLI `verify-wave [--defer-ast-violations]` | `Implemented` |
| 35 | **Checkpoint Quality Gate** | `models.py` (`Wave.checkpoint_gates`); `worktree.py` (`resolve_checkpoint_gates`, `_run_checkpoint_gates`) | `.parallel-config.json` / `pyproject.toml` (`checkpoint_gates`), autodetección del stack; CLI `merge [--skip-gates \| --strict-gates]` | `Implemented` |
| 36 | **Monotonic Status Merger** | `status_merger.py` (`get_status_merger`, `merge_sprint_status_yaml`, `merge_markdown_task_checklists`, `merge_beads_issues_jsonl`, `merge_markdown_ticket_status`) | Fusión de 3 vías de **Status Tracker** en `merge`; CLI `merge-status` | `Implemented` |
| 37 | **AST Registry Merger** | `registry_merger.py` (`is_python_registry_candidate`, `merge_python_additive_registry`) | Invocado en `merge` para `ADDITIVE_REGISTRY` de Python (`__init__.py`, `cli.py`, `*/mcp/server.py`) | `Implemented` |
| 38 | **Partial Barrier Merge** | `worktree.py` (`PartialMergeOutcome`, `merge_wave`, `last_merge_outcome`); `runner.py` (`WaveRunSummary.partial_merge_used`) | `.parallel-config.json` (`partial_merge`), CLI `merge [--partial-merge \| --no-partial-merge]` | `Implemented` |
| 39 | **Culprit Bisection** | `worktree.py` (`WorktreeManager._isolate_culprit_tracks_by_bisection`) | Invocado automáticamente ante fallo de `checkpoint_gates` en `merge` (`partial_merge=True`) | `Implemented` |
| 40 | **Barrier Feedback** | `models.py` (`BarrierFeedback`); `worktree.py` (`_save_barrier_feedback`, `load_barrier_feedback`, `_record_track_barrier_nack`) | `.parallel/barrier-feedback-<story_id>.json`, `<worktree>/.tmp/barrier-feedback.json`, inyectado en `.tmp/track-context.md` | `Implemented` |
| 41 | **Safety Backup Branch** | `worktree.py` (`_preserve_failed_track_branch`, `WorktreeRollbackManager.rollback_wave`) | Ramas Git `backup/wave-<K>-<track>-failed-<ts>` y `backup/wave-<K>-before-rollback-<ts>` | `Implemented` |
| 42 | **Wave Abort** | `worktree.py` (`WorktreeManager.abort_wave`, `WorktreeRollbackManager.abort_wave`); `cli.py` (`abort-wave`) | Restablece `parallel/track-*` a `HEAD`, limpia `wave-plan.json` y `barrier-feedback-*.json`; CLI `abort-wave` | `Implemented` |
| 43 | **LIFO Wave Rollback** | `worktree.py` (`LIFORollbackViolationError`, `rollback_wave`, `read_parallel_state`); `SDDAdapterProtocol.reset_tasks_status` | `.parallel/state.json`, `backup/wave-<K>-before-rollback-<ts>`; CLI `rollback-wave` | `Implemented` |
| 44 | **EffortTier** | `models.py` (`EffortTier`); `autopilot.py` (`_MODEL_MAP`, `resolve_model_for_effort`) | `wave-plan.json` (`effort`), `--effort` / `CLAUDE_CODE_SUBAGENT_EFFORT` | `Implemented` |
| 45 | **TaskStructuralSignals** | `models.py` (`TaskStructuralSignals`); `scheduler.py` (`compute_structural_signals`); `worktree.py` (`_track_merge_priority`) | `wave-plan.json` (`tasks[].structural_signals`) | `Implemented` |
| 46 | **Routing Override** | `models.py` (`RoutingOverride`); `manifest.py` (`load_routing_overrides`, `apply_routing_overrides`); `cli.py` (`--routing-file`) | JSON externo `routing-overrides.json`; CLI `--routing-file` en `plan`, `prepare`, `run-guide`, `autopilot` | `Implemented` |
| 47 | **TaskIntentVector** | *Planificado:* contrato `TaskIntentVector` | *Planificado:* `wave-plan.json` (`intent_vector`), CLI `--intent-file`, `--extractor` | `Planned (Epoch II)` |
| 48 | **Intent Collision Classifier** | *Planificado:* `IntentCollisionClassifier`, `ConflictType.INTENT_COLLISION` | *Planificado:* `predictions.json`, aristas `intent_collision` en `wave-plan.json` | `Planned (Epoch II)` |
| 49 | **Bounded Cyclic Review** | `runner.py` (`BoundedCyclicReviewPolicy`, `IterationDirective`, `ReviewVerdict`) | `.tmp/exhaustion-triage.json`, CLI `autopilot --policy cyclic-review --max-iterations` *(conexión CLI del revisor planificada)* | `Implemented (Core) / Planned (CLI Wiring)` |
| 50 | **Run Manifest** | `manifest.py` (`WaveRunManifest`, `TrackManifestEntry`, `harvest_wave_manifest`, `save_wave_manifest`) | `.parallel/wave-<K>-manifest.json`, `.parallel/run-manifest.json`; emitido en `verify-wave`, `merge`, `autopilot --execute` | `Implemented` |
