# 🏛️ SDD-Parallel — Arquitetura do Sistema (SSOT)

<p align="center">
  <b>🌐 Idioma / Language:</b>
  <a href="../../../ARCHITECTURE.md">English</a> |
  <a href="../zh-CN/ARCHITECTURE.md">简体中文</a> |
  <a href="../es/ARCHITECTURE.md">Español</a> |
  <b>Português (BR)</b> |
  <a href="../ja/ARCHITECTURE.md">日本語</a> |
  <a href="../ko/ARCHITECTURE.md">한국어</a> |
  <a href="../ru/ARCHITECTURE.md">Русский</a>
</p>

**Versão:** 0.2.3  
**Status:** Espinha Dorsal Arquitetural Aprovada (SSOT)

---

## 1. Visão Geral dos Módulos Arquiteturais

O sistema `sdd-parallel` é estruturado em três subsistemas fracamente acoplados, orquestrados por meio da representação canônica de grafo **TaskNode** (`src/sdd_parallel/models.py`):

```mermaid
flowchart LR
    subgraph Adapters["Subsistema 1: Adaptadores Polimórficos de Kits (SDDAdapterProtocol)"]
        A1["Adaptador BMAD\n(v6 sprint-status.yaml & v7 initiative tickets.toml)"]
        A2["Adaptador Spec Kit\n(.specify/specs/*/tasks.md + extensão oficial)"]
        A3["Adaptador GSD\n(.planning/phases/*-PLAN.md + STATE.md)"]
        A4["Adaptador OpenSpec\n(openspec/changes/*/tasks.md + cabeçalhos v1.16+)"]
        A5["Adaptador Beads\n(.beads/issues.jsonl + sincronização dolt DB)"]
        A6["Adaptador Custom Manifest\n(.parallel/custom-kit.yaml)"]
    end

    subgraph Engine["Subsistema 2: Motor DAG Hexagonal e Resolvedor de Conflitos"]
        E1["ASTHotspotScanner\n(Heurística em 3 Passadas & Symbol Linking)"]
        E2["CRGSidecarAdapter\n(code-review-graph v2.3.9 Call-Graph Ponderado WAL)"]
        E3["BSPWaveScheduler\n(WavePlan First-Fit Guloso, K-Tracks, Checkpoints)"]
    end

    subgraph Actuation["Subsistema 3: Provisionador de Track Slot, WaveRunner e Barrier Checkpoint"]
        W1["prepare / claim-track / WaveRunner\n(Track Slot track-<id> + Reset In-Place)"]
        W2["Scope Guard em Três Camadas\n(PreToolUse + Terminal Guard + OS chmod a-w)"]
        W3["Barrier Checkpoint (verify-wave / merge)\n(Pre-Merge AST Diff Gate + Monotonic Status Merger + Checkpoint Quality Gate)"]
    end

    Adapters --> E1 & E2
    E1 & E2 --> E3
    E3 --> W1
    W1 --> W2 --> W3
```

### 1.1. Arquitetura Hexagonal de Adaptadores e `SDDAdapterProtocol`

Seguindo o padrão de Portas e Adaptadores (Arquitetura Hexagonal), o núcleo do `sdd-parallel` interage com todos os frameworks **SDD Kit** exclusivamente por meio do contrato estritamente tipado `SDDAdapterProtocol` **Kit Adapter** (`src/sdd_parallel/adapters/__init__.py`). O motor central não contém caminhos de domínio codificados de forma fixa nem ramificações específicas de kits:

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

A fronteira arquitetural isola de forma limpa o parsing de **SDD Kit** do controle universal de concorrência:

| Estágio / Responsabilidade do Pipeline | Subsistema Responsável | Papel Arquitetural e Mecanismos |
| :--- | :---: | :--- |
| **Parsing de Artefatos e Conversão em `TaskNode`** | **Kit Adapter** | Faz o parsing de formatos **SDD Kit** (YAML, checklists Markdown, JSONL, TOML). Converte itens em objetos **TaskNode** canônicos (`write_files`, `read_files`, `depends_on`). |
| **Bloqueadores de Wave 0 e Portões Pre-Flight** | **Kit Adapter** | Impõe portões de prontidão específicos do kit (`check_wave_zero_blockers`, `check_preflight_context_gate`): status git limpo, arquivos de contexto de **Epic** no BMAD e higiene de checklists no Spec Kit. |
| **Classificação AST `FileRole` e `Symbol Linking`** | `Core Engine` | Analisador estático em 3 passadas (`ASTHotspotScanner`) que classifica **Spine File**, **Additive Registry** e **Standard Module** e vincula símbolos a **Write Surface** / **Impact Radius**. |
| **`Impact Radius` Semântico** | `Core Engine` | Calcula o **Impact Radius** ponderado por grafo de chamadas ($W_A \cap I_B$) usando `CRGSidecarAdapter` (`code-review-graph v2.3.9` WAL). |
| **Particionamento de `WavePlan` (BSP Scheduler)** | `Core Engine` | `BSPWaveScheduler` guloso `First-Fit` determinístico que atribui unidades **WaveTrack** livres de conflitos por **Wave**, garantindo cobertura de 100% de **TaskNode** e aciclicidade de Kahn. |
| **Provisionamento de `Track Slot`** | `Core Engine` + **Kit Adapter** | O núcleo provisiona diretórios permanentes **Track Slot** (`track-<id>`) e permissões de SO (`chmod a-w`). O **Kit Adapter** fornece `get_allowed_write_globs()` e `get_forbidden_files()`. |
| **Instruções de Inicialização do `Track Worker`** | **Kit Adapter** | Gera comandos nativos de worker (`/speckit.implement`, `/gsd-execute-phase`, `/openspec-apply`, `bd update`, `/bmad-build` ou template customizado `worker_command`). |
| **`Scope Guard` em Três Camadas** | `Core Engine` | Aplica hook `PreToolUse`, interceptação de comandos no Terminal Guard (`Bash`, `run_command`) e travas de somente leitura do SO contra **LockManifest**. |
| **Execução `WaveRunner` em Depth-0** | `Core Engine` | Executa processos **WaveTrack** concorrentemente (`SingleShotExecutionPolicy`, `BoundedCyclicReviewPolicy`) com timeouts de árvore de processos e correlação via `.tmp/runner-session.json`. |
| **`Monotonic Status Merger`** | **Kit Adapter** + `Core` | O núcleo orquestra o git merge de barreira; um reconciliador especializado de semirreticulado (`status_merger.py`) faz o merge de arquivos **Status Tracker** sem marcadores de conflito. |
| **Co-Consistência de Estado e BD Pós-Merge** | **Kit Adapter** + `Core` | `update_state_on_merge()` polimórfico garante que motores embarcados (ex.: Beads Dolt DB via `bd import --allow-stale`) e logs monolíticos (`.planning/STATE.md`) sincronizem imediatamente após o merge 3-way. |
| **`LIFO Wave Rollback`** | `Core Engine` + **Kit Adapter** | O núcleo cria uma **Safety Backup Branch** (`backup/wave-<K>-before-rollback-*`) e redefine `HEAD`; o **Kit Adapter** reverte **TaskStatus** polimorficamente via `reset_tasks_status()`. |

### 1.3. Coexistência Multi-Kit e Guarda de Ambiguidade Fail-Closed

Repositórios frequentemente contêm artefatos de múltiplos frameworks **SDD Kit** (por exemplo, `_bmad-output/` histórico junto com `.specify/` ativo do GitHub Spec Kit, ou RFCs do OpenSpec pareados com fases de implementação do GSD):
1. **Preferência Explícita:** A opção de CLI `--kit <name>` ou a chave `"default_kit"` em `.parallel-config.json` / `pyproject.toml` tem precedência absoluta.
2. **Guarda de Ambiguidade Fail-Closed (`kit="auto"`):** `get_adapter()` consulta cada **Kit Adapter** detectado via `load_tasks(include_done=False)`. Se apenas um framework contiver unidades **TaskNode** inacabadas (`len(active_tasks) > 0`), ele é ativado automaticamente; se dois ou mais frameworks contiverem simultaneamente unidades **TaskNode** inacabadas, `get_adapter()` falha de modo fechado levantando `AmbiguousMultiKitError` (código de saída `1` na CLI), instruindo o operador a informar `--kit <name>` ou configurar `"default_kit"`.
3. **Telemetria Diagnóstica:** `diagnose_multi_kit_coexistence()` alerta o operador sobre frameworks **SDD Kit** coexistentes sem interromper o pipeline após a resolução de um kit ativo.
4. **Perímetro Default-Deny (`LockManifest`):** O isolamento de escrita dentro de cada **Track Slot** é imposto por `allowed_write_globs` default-deny em `.parallel-lock.json` (restringindo mutações estritamente à **Write Surface** da trilha, `tests/**`, `.tmp/**` e `adapter.get_allowed_write_globs()`) combinado com `forbidden_files` explícitos para escopos de **WaveTrack** irmãos e artefatos **Protected Contract**.

---

## 2. Modelo Matemático de Conflitos e Taxonomia de Arquivos

Para cada **TaskNode** inacabado $T_i$, o motor avalia:
- $W(T_i)$ — **Write Surface**: conjunto de arquivos que o **TaskNode** cria ou modifica (`write_files`).
- $R(T_i)$ — **Read Surface**: conjunto de arquivos que o **TaskNode** lê ou importa como pré-requisitos (`read_files`).
- $I(T_i)$ — **Impact Radius**: vizinhança de dependência ponderada ao redor de $W(T_i)$, calculada via `CRGSidecarAdapter` (`code-review-graph v2.3.9`, método `get_impact_radius_sql` com `resolution="direct"`, `min_impact_score=0.5`, decaimento $\gamma = 0.7$ ao longo das arestas `CALLS=1.0`, `INHERITS/IMPLEMENTS/OVERRIDES=0.9`, `TESTED_BY=0.8`, `IMPORTS_FROM=0.7`), opcionalmente enriquecida por referências de leitura contextual via **Symbol Linking**.

### 2.1. Três Classes `FileRole` na Base de Código

1. **Spine File (`FileRole.SPINE`):**
   - Definições de esquema, especificações de contrato (`is_contract_file()`), representações intermediárias globais e módulos sequenciais de migração/esquema (`SCHEMA_VERSION`, `auto_migrate`, `models.py`/`schema.py`, ou grau topológico $\text{In-Degree} \ge 5$).
   - **Regra:** Unidades **TaskNode** que compartilham um **Spine File** em sua **Write Surface** **nunca são agendadas na mesma Wave** e são serializadas em uma cadeia estrita de dependências (`SPINE_ORDER`).
2. **Additive Registry (`FileRole.ADDITIVE_REGISTRY`):**
   - Pontos de entrada de alto nível onde funcionalidades registram comandos ou exportações independentes (`cli.py` com `@app.command`, `mcp/server.py` com `@mcp.tool`, `__init__.py` com `__all__`).
   - *Invariante Arquitetural (ADR-0002):* Utilitários compartilhados de formatação (`console.py`, `markdown.py`, `egress/`) são estritamente excluídos da classificação **Additive Registry** e permanecem como **Standard Module** (`FileRole.STANDARD`).
   - **Regra:** Unidades **TaskNode** que se intersectam *apenas* em arquivos **Additive Registry** genuínos **podem executar concorrentemente** em diretórios **Track Slot** separados com orientação append-only injetada no **Track Context** (`.tmp/track-context.md`). A reconciliação determinística 3-way é garantida para artefatos **Status Tracker** (`status_merger.py`). Arquivos **Additive Registry** Python (`cli.py`, `__init__.py`, `*/mcp/server.py`) são mesclados via **AST Registry Merger** (`registry_merger.py`: imports de cabeçalho disjuntos, `__all__` e funções/comandos top-level ortogonais), com fallback fail-closed (`None` $\to$ **Partial Barrier Merge**) caso corpos de funções existentes ou símbolos colidentes sejam modificados.
3. **Standard Module (`FileRole.STANDARD`):**
   - Módulos regulares de lógica de negócios, adaptadores, apresentação e testes.
   - **Regra:** Qualquer interseção de **Write Surface** $W(A) \cap W(B) \neq \emptyset$ cria uma **Type-1 Collision**, a menos que **Intra-File Function Isolation** seja verificada: as especificações declaram funções distintas em `shared_function_notes`, e `ASTHotspotScanner.are_functions_isolated()` comprova que ambas as funções existem e possuem zero arestas de chamada diretas ou transitivas dentro do arquivo (`_has_isolated_function_scope`, falhando de modo fechado em `UNRESOLVED_CALL`). Arquivos **Standard Module** nunca são isentos dos cálculos de **Impact Radius**.

### 2.2. Pipeline AST Estático em Três Passadas, `Symbol Linking` e Extração de Tokens (`ASTHotspotScanner`)

Em conformidade com a **Invariante 7 (Arquitetura Anti-Overfitting & Invariant-First)**, os papéis dos arquivos são determinados dinamicamente sem nomes de projeto codificados manualmente (`src/sdd_parallel/ast_scanner.py`):
1. **Passada 1 (Indexação de Assinaturas e Símbolos):** Busca palavras-chave de migração (`_SPINE_KEYWORDS = ("SCHEMA_VERSION", "auto_migrate", "_migrate_v")`) $\to$ `has_schema_version`, e indexa classes, funções e constantes em maiúsculas de nível superior em `_symbols_to_files`.
2. **Passada 2 (Grafo de Imports e Inspeção de Decoradores):** Percorre nós `Import`/`ImportFrom` para calcular In-Degree (`len(meta.imported_by)`) e inspeciona `decorator_list` buscando padrões de registro usando dicas de receptores delimitadas por token (`_ROUTER_RECEIVER_HINTS` em `@app.command`, `@router.get`, `@mcp.tool`, etc.; `@get`/`@register`/`@command` isolados e receptores que não são roteadores como `@cache_client.get` permanecem `FileRole.STANDARD`).
3. **Passada 3 (Classificação Determinística `SPINE > ADDITIVE_REGISTRY > STANDARD`):**
   - Testes (`tests/`, `test_*.py`, `*_test.py`) $\to$ sempre `STANDARD`.
   - `SPINE`: verificado primeiro via `is_contract_file(rel_path, self.contract_globs)` correspondendo a `DEFAULT_CONTRACT_GLOBS` (`**/schemas/**`, `**/schema.py`, `**/models/**`, `**/migrations/**`, `**/versions/**`, `openapi.json`, `openapi.yaml`, `*.proto`), ou `has_schema_version == True`, ou nome de arquivo em `{"models.py", "schema.py"}`, ou centralidade topológica $\text{In-Degree} \ge 5$.
   - **Spine Bucket (Classe C):** `DEFAULT_SPINE_BUCKET_GLOBS` (`**/migrations/**`, `**/versions/**`, `docs/adr/**`) mapeados via `extract_spine_bucket()` serializam unidades **TaskNode** concorrentes que criam arquivos com nomes diferentes dentro do mesmo diretório ordenado.
   - `ADDITIVE_REGISTRY`: se `has_registry_decorators == True` $\lor$ nome de arquivo em `{"cli.py", "__init__.py"}` $\lor$ `*/mcp/server.py`.
   - `STANDARD`: todos os módulos restantes.
4. **Symbol Linking (`link_task_symbols` / `link_tasks`, Invariante Context-Read vs Target-Write):**
   - Resolve nomes de classes, funções e constantes em maiúsculas referenciados no título, na descrição e nas notas de um **TaskNode** para caminhos de arquivo do repositório sem inspecionar `FileRole`.
   - Se a **Write Surface** (`write_files`) do **TaskNode** estiver inicialmente vazia (especificação apenas por símbolos), os arquivos resolvidos preenchem `write_files` (priorizando primeiro os símbolos do título).
   - Se `write_files` já não estiver vazia, símbolos referenciados adicionalmente em outros arquivos são tratados como dependências Context-Read e anexados estritamente ao **Impact Radius** (`impact_files`), preservando verificações de **Type-2 Collision** ($W_A \cap I_B \neq \emptyset$) sem causar falsa serialização de **Spine File**.
5. **Extração de Namespace Token (Classe D):** `extract_namespace_tokens()` extrai flags de CLI normalizadas (`ns:CLI:--flag`), variáveis de ambiente (`ns:ENV:VAR`) e rotas HTTP (`ns:ROUTE:METHOD /path`) a partir das descrições de tarefas (filtrando seções somente leitura e cláusulas negadas) para detectar riscos de **Type-2 Collision** entre arquivos distintos.
6. **Fronteira Poliglota:** O parsing AST embutido sem dependências (`ast_scanner.py`, `registry_merger.py`) tem como alvo nativo o Python; para repositórios JS/TS, Go, Rust e Java, o planejamento e a segurança da barreira apoiam-se em `code-review-graph` (Tree-sitter), `DEFAULT_CONTRACT_GLOBS`, `DEPENDENCY_DRIFT` e **Partial Barrier Merge**.

### 2.3. Tipos de Arestas do Grafo de Conflitos (`ConflictEdge`)

1. **`EXPLICIT_DEP` (Aresta Direcionada $A \to B$):** Dependência explícita declarada no roadmap ou requisito de fluxo de dados. A tarefa $B$ executa na onda $\text{wave}(B) > \text{wave}(A)$.
2. **`SPINE_ORDER` (Aresta Direcionada $A \to B$):** Cadeia sequencial que modifica um **Spine File** ou compartilha um **Spine Bucket** (`extract_spine_bucket()`, Classe C — ex.: migrações de banco `005_a.sql` vs `005_b.sql`).
3. **`DIRECT_COLLISION` (Aresta Não Direcionada de **Type-1 Collision** $A \leftrightarrow B$):** $W(A) \cap W(B) \setminus \text{AdditiveRegistries} \neq \emptyset$ fora de **Intra-File Function Isolation**. As tarefas $A$ e $B$ não podem compartilhar uma **Wave** ($\text{wave}(A) \neq \text{wave}(B)$).
4. **`SEMANTIC_COLLISION` (Aresta Não Direcionada de **Type-2 Collision** $A \leftrightarrow B$):** $(W(A) \cap I(B)) \cup (W(B) \cap I(A)) \neq \emptyset$. A tarefa $A$ modifica um módulo dentro do **Impact Radius** da tarefa $B$.
5. **`NAMESPACE_COLLISION` (Aresta Não Direcionada de **Type-2 Collision** $A \leftrightarrow B$, Classe D):** Entradas **Namespace Token** sobrepostas (`ns:CLI:*`, `ns:ENV:*`, `ns:ROUTE:*`) entre arquivos distintos.

---

## 3. Contratos Principais de Artefatos em Runtime

### 3.1. Contrato `Track Context` (`.tmp/track-context.md` & `ACTIVE_TRACK.md`)

Gerado por `sdd-parallel prepare --wave K` dentro de cada **Track Slot** e injetado no contexto do **Track Worker** (com `ACTIVE_TRACK.md` fornecendo um HUD na IDE mascarado via `git info/exclude`):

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

### 3.2. `LockManifest` em Runtime (`.parallel-lock.json`)

Perímetro de segurança legível por máquina, analisado pelos hooks `PreToolUse` do **Scope Guard** para avaliação de acesso em submilissegundos (o esquema serializado preserva a chave de transporte `"stories"` para compatibilidade retroativa):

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

## 4. Mecanismos Técnicos Não Invasivos e Suporte a 6 Kits

### 4.1. Sincronização Não Invasiva de Ambiente e Poluição Zero no Worktree

Para garantir que processos **Track Worker** iniciem com `git status --porcelain == ""` em todos os 6 frameworks **SDD Kit**:
1. **Track Context** é gravado em `.tmp/track-context.md` e `ACTIVE_TRACK.md` (com `.tmp/` no `.gitignore` e `ACTIVE_TRACK.md` em `git info/exclude`).
2. **LockManifest** é gravado em `.parallel-lock.json` (mascarado via `.gitignore` / `git info/exclude`).
3. **Sincronização de Ambiente (`sync_environment()`):** Durante `prepare_wave()`, diretórios pesados de dependências (`.venv`, `node_modules`, `.cache`) e arquivos de ambiente (`.env`, `.env.local`, `.env.development`) são vinculados ou copiados de `repo_root` para o **Track Slot** e adicionados a `.git/worktrees/<worktree-name>/info/exclude`.
4. **Overlays de Kit:** Shims de runtime específicos de framework (como `_bmad/custom/bmad-build.user.toml` para BMAD ou injeção de `SPECIFY_FEATURE` para GitHub Spec Kit) são isolados via `info/exclude`.
5. Em todos os 6 frameworks, `git status --porcelain` permanece **100% limpo**, evitando interrupções por árvore suja e poluição por linters não commitados.

### 4.2. Validação de Contrato de Wave 0 e Travamento de `Protected Contract`

Antes do início do planejamento ou execução de uma **Wave**, o `sdd-parallel` audita a prontidão da **Wave 0** e congela artefatos **Protected Contract** (`get_forbidden_files()`):
- **GitHub Spec Kit:** Valida `.specify/specs/**/tasks.md` e fornece o pacote de extensão oficial (`extension.yml` & `commands/`). Trava `.specify/memory/constitution.md`, `.specify/feature.json`, `spec.md`, `plan.md` e `data-model.md`.
- **GSD (Get Shit Done):** Ingere planos de fase `.planning/phases/*-PLAN.md` via Artifact Hijack, travando `.planning/STATE.md`, `.planning/ROADMAP.md`, `.planning/PROJECT.md` e `.planning/REQUIREMENTS.md`.
- **OpenSpec:** Ingere propostas de mudança `openspec/changes/*/tasks.md` suportando hashes finais CommonMark (`## Title ##`, v1.16.1 `#2205`), travando `openspec/project.md`, `openspec/specs/**`, `openspec/config.yaml`, `.openspec.yaml` e diretórios de mudanças irmãos.
- **Beads:** Faz o parsing de `.beads/issues.jsonl` (ou `beads.jsonl`), travando `.beads/config.yaml`, com sincronização automática de Dolt DB no merge via `bd import --allow-stale`.
- **BMAD Method:** Suporta artefatos legados v6 e árvores nativas de iniciativa v7 (`tickets.toml`, `story-*-plan.md`, mapeamento do status `built` para `REVIEW`); portões **Wave 0** / pre-flight validam `epic-<N>-context.md` compilado na v6 ou imutabilidade de `tickets.toml` na v7.
- **Custom SDD Manifest:** Ingere manifestos declarativos `.parallel/custom-kit.yaml` inicializados via `sdd-parallel init-custom`, travando caminhos declarados em `forbidden_files`.

### 4.3. Cálculo Semântico de `Impact Radius` via `CRGSidecarAdapter`

Para capturar riscos de **Type-2 Collision** sem desestabilizar ambientes de desenvolvimento:
1. **Ancoragem na Raiz do Repositório Principal:** `CRGSidecarAdapter` inicializa `code-review-graph v2.3.9` com `main_repo_root`, traduzindo caminhos relativos de worktree para evitar `GraphRootMismatchError`.
2. **Compatibilidade com Modo WAL:** Como `get_impact_radius_sql` cria tabelas temporárias (`CREATE TEMP TABLE _impact_seeds`), as conexões operam em modo padrão SQLite WAL a partir do processo do repositório principal (`.code-review-graph/graph.db`).
3. **Supressão de Ruído do Tree-Sitter:** As consultas impõem `resolution="direct"` e `min_impact_score=0.5`, filtrando chamadas polimórficas de métodos não resolvidas.

### 4.4. `Monotonic Status Merger` Polimórfico

Nos merges de **Barrier Checkpoint** (`sdd-parallel merge --wave K`), a progressão do **Status Tracker** é reconciliada deterministicamente entre frameworks (`status_merger.py` via `get_status_merger()`):
1. **BMAD (`sprint-status.yaml`, `stories.yaml`, `story-*-plan.md`):** Semirreticulado monotônico por ranque:
   $$\text{Rank}: \quad \texttt{backlog} (0) < \texttt{ready-for-dev} (1) < \texttt{in-progress} (2) < \texttt{review / built} (3) < \texttt{done / dropped} (4)$$
   Seleciona $\max(\text{rank}(base), \text{rank}(ours), \text{rank}(theirs))$ preservando estilo e comentários YAML; `merge_markdown_ticket_status()` reconcilia campos `status:` no frontmatter Markdown.
2. **GitHub Spec Kit e OpenSpec (Checklists Markdown `tasks.md`):** `merge_markdown_task_checklists(base, ours, theirs)` reconcilia itens correspondentes a `- [ ] <id>: <desc>` ou `- [ ] <desc>`. Qualquer branch que marque uma tarefa como concluída transiciona o status final para `[x]` ($\max(\text{todo}, \text{done}) = \text{done}$).
3. **Beads (`.beads/issues.jsonl`):** `merge_beads_issues_jsonl(base, ours, theirs)` faz streaming de registros JSONL, casa por `id` e avança monotonicamente o status da issue (`open < in-progress < closed`).
4. **Commit Pós-Merge no GSD:** Sintetiza tarefas concluídas da fase via `update_state_on_merge()` e commita o estado atualizado da fase em `.planning/STATE.md`.
5. **Custom Manifest:** `status_ranks` em `.parallel/custom-kit.yaml` mapeia strings de status customizadas para valores canônicos **TaskStatus** durante `CustomManifestAdapter.load_tasks()`; no **Barrier Checkpoint**, `get_status_merger()` seleciona o reconciliador 3-way apropriado por caminho/extensão do arquivo (YAML `sprint-status`, Markdown `tasks.md` / arquivos de ticket, ou `.jsonl` do Beads) sem ler `custom-kit.yaml` diretamente.
6. **Proteção UTF-8 BOM (`utf-8-sig`):** Toda a E/S de arquivos **Status Tracker** e de configuração utiliza codificação `utf-8-sig`, neutralizando marcadores BOM invisíveis do Windows PowerShell (`\ufeff`).

### 4.5. Diretórios Fixos `Track Slot` (`track-<id>`) e Reset In-Place (Pegada $O(1)$, ADR-0003)

Em vez de recriar diretórios no sistema de arquivos a cada **Wave**, o orquestrador provisiona um pool fixo de $K = \text{max\_tracks}$ diretórios permanentes **Track Slot** (`track-a`, `track-b`, ..., `track-<id>`):
- **Layout Padrão (`layout="local"`):** Os slots são provisionados dentro do repositório em `.worktrees/<track_id>`. Passar `--antigravity-layout` posiciona os slots em `~/.gemini/antigravity/worktrees/<Project>/<track_id>` com ponteiros junction/symlink em `.worktrees/<track_id>`.
- **Guarda de Worktree do Git 2.48:** O provisionamento de slots impõe estritamente `git -c worktree.useRelativePaths=false worktree add ...` com caminhos absolutos resolvidos, evitando que o Git 2.48+ injete `extensions.relativeWorktrees` em `.git/config` para contêineres rodando Git `< 2.48`.
- **Reset In-Place:** Ao transicionar entre passos de **Wave**, os diretórios permanecem no disco, eliminando erros de `Missing Folder` em janelas da IDE. Cada **Track Slot** revincula atomicamente sua **Track Branch** via:
  ```powershell
  git checkout -B parallel/<track_id> <resolved_base> ; git clean -fd
  ```

### 4.6. `Scope Guard` com Defesa em Profundidade em Três Camadas e `Scope Escalation`

1. **Camada 1 (Hook PreToolUse e Sandbox Claude Code):** Intercepta ferramentas de mutação de arquivos (`write_to_file`, `replace_file_content`, `multi_replace_file_content`, `write_file`, `edit_file`, `Write`, `Edit`, `MultiEdit`, `NotebookEdit`) e executores de comandos contra `.parallel-lock.json` (`blast_radius_guard.py`). Provisiona automaticamente `.claude/settings.local.json` com `"permissions": {"blockWritesOutsideWorkingDirectories": true}` (mascarado via `info/exclude`).
2. **Camada 2 (Terminal Guard):** Intercepta ferramentas de execução de shell (`Bash`, `bash`, `run_command`, `execute_command`, `cmd`, `powershell`, `terminal`, `Terminal`) e bloqueia tentativas de contorno de escrita (padrões `>`, `>>`, `sed -i`, `rm`, `mv`, `cp`, `tee`, `Set-Content`, `Out-File`, `python open`) direcionadas a `forbidden_files` ou caminhos fora de `allowed_write_globs`.
3. **Camada 3 (Travas de Somente Leitura do SO):** Aplica permissões de sistema de arquivos (`chmod a-w`) a `forbidden_files` combinado com `git config core.fileMode false` (as permissões do SO permanecem invisíveis ao Git, mantendo o status limpo).
4. **Protocolo Dinâmico de `Scope Escalation`:** Quando o hook `PreToolUse` via stdin nega uma mutação (`record_escalation=True`), `record_scope_escalation()` registra a solicitação em `<worktree>/.tmp/scope-escalation.json`. Em `verify-wave`, `check_scope_escalations()` coleta solicitações pendentes, `defer_escalated_task()` anexa os arquivos solicitados à **Write Surface** do **TaskNode** (`ESCALATED_DEFERRED`), remove a tarefa escalada da **Wave** atual, reagenda o trabalho restante via `BSPWaveScheduler.reschedule_remaining_waves()` e persiste o histórico de auditoria em `.parallel/escalations.json`.
5. **Portão de Verificação (`verify_wave`):** Inspeção multi-commit auditando `git diff $(git merge-base HEAD HEAD_track)...HEAD` antes do merge.

### 4.7. Motor de `Wave Abort` e `LIFO Wave Rollback`

- **`abort-wave --wave K` (**Wave Abort**):** Com `fixed_slots=True` padrão, redefine as branches **Track Slot** (`parallel/track-*`) in-place para `HEAD` do repositório sem tocar em `master`; com `--dynamic-worktrees`, remove diretórios efêmeros e exclui branches `parallel/wave-*`. Limpa `.parallel/wave-plan.json` e `.parallel/barrier-feedback-*.json` obsoletos.
- **`rollback-wave --wave K [--save-backup]` (**LIFO Wave Rollback**):**
  - Impõe estritamente ordem LIFO contra `.parallel/state.json` (apenas a **Wave** mesclada mais recentemente pode ser revertida; caso contrário, `LIFORollbackViolationError`).
  - Cria uma **Safety Backup Branch** imutável `backup/wave-<K>-before-rollback-<timestamp>`.
  - Redefine atomicamente `master` para o commit pré-merge (`--to-commit` ou `pre_merge_head` registrado).
  - Reverte polimorficamente **TaskStatus** (`reset_tasks_status`) em todas as 6 implementações de **Kit Adapter** e limpa artefatos de onda (`cleanup_wave_artifacts`).

### 4.8. `Pre-Merge AST Diff Gate`, `Checkpoint Quality Gate` e `Partial Barrier Merge`

- **Resolvedor Universal de Portões (`resolve_checkpoint_gates`):**
  1. *Prioridade 1:* `.parallel-config.json` (`checkpoint_gates: [...]`).
  2. *Prioridade 2:* `pyproject.toml` (`[tool.sdd-parallel].checkpoint_gates`).
  3. *Prioridade 3:* Detecção automática de stack (Python `pytest/ruff/mypy`, Node/TS `npm test`, Rust `cargo test`, Go `go test ./...`).
- **Resiliência a Suíte Vazia (`_is_no_tests_collected`):** Código de saída 5 no pytest (`NO_TESTS_COLLECTED`) ou `"no test files found"` não reprova o merge, a menos que `--strict-gates` esteja habilitado.
- **Pre-Merge AST Diff Gate (`ast_diff_gate.py`):** Executado dentro de `WorktreeManager.verify_wave()` entre `>= 2` diretórios **Track Slot** ativos antes de `git merge`. Detecta ciclos virtuais de importação entre trilhas (Tarjan SCC, Classe G), deriva de assinaturas/padrões/constantes vs `merge-base` (Classes A/B), funções auxiliares novas duplicadas via AST shingles normalizados (Jaccard $\ge 0.75$, Classe F) e edições concorrentes em manifestos/lockfiles de dependências (Classe H). Sempre que ocorrem achados `ERROR` de AST, `verify_wave()` invoca **incondicionalmente** `_record_track_barrier_nack()` para criar uma **Safety Backup Branch** e emitir **Barrier Feedback** (`.parallel/barrier-feedback-<story_id>.json` e `<worktree>/.tmp/barrier-feedback.json`); passar `--defer-ast-violations` adicionalmente reagenda a **WaveTrack** infratora para uma **Wave** subsequente via `defer_escalated_task()` e grava `.parallel/escalations.json`.
- **Partial Barrier Merge (Padrão) e Rollback Atômico Estrito (`--no-partial-merge`):** A CLI `sdd-parallel merge --wave K` assume `partial_merge=True` por padrão (ordenado por centralidade `TaskStructuralSignals` via `_track_merge_priority()`): commits de **Track Branch** saudáveis pousam incrementalmente em um `master` limpo, enquanto unidades **WaveTrack** conflitantes ou reprovadas em portões são isoladas por **Culprit Isolation** determinística (`_isolate_culprit_tracks_sequentially()`), preservadas em uma **Safety Backup Branch** (`backup/wave-<K>-<track>-failed-<ts>`), registradas como **Barrier Feedback** e reagendadas via `BSPWaveScheduler.reschedule_remaining_waves()`. Passar `--no-partial-merge` impõe rollback transacional estrito de tudo-ou-nada (`git merge --abort` + `git reset --hard pre_merge_head`).

### 4.9. Demonstração Autônoma Offline de Merge-Bomb (`sdd-parallel demo`)

O comando autônomo `sdd-parallel demo [--kit {bmad,spec-kit,gsd,openspec,beads,custom,all}] [--stage {1,2,3,4}] [--keep-temp]` gera um repositório efêmero e verifica planejamento central, isolamento, **AST Registry Merger** e execução real do **Checkpoint Quality Gate** offline, sem chaves de LLM ou acesso à rede (`< 5s` por kit):
1. Classificação AST `FileRole` (`SPINE`, `ADDITIVE_REGISTRY`, `STANDARD`).
2. Detecção de **Type-2 Collision** ($W_{1-2} \cap I_{2-1} \neq \emptyset$) evitando bombas de merge.
3. Provisionamento fixo de **Track Slot**, imposição de **Scope Guard** e verificação de status Git limpo.
4. Merge de **Barrier Checkpoint** e reconciliação monotônica 3-way de **Status Tracker**.
5. `--kit all` executa validação sequencial nos 5 kits embutidos (`bmad`, `spec-kit`, `gsd`, `openspec`, `beads`) com resumo `5/5 SDD KITS VERIFIED`, enquanto `--kit custom` valida independentemente o cenário sintético de **CustomManifestAdapter**. `--stage 1..4` executa estágios individuais em layout Callout-First.

### 4.10. Referência Completa de Comandos e Flags da CLI

| Comando | Finalidade | Flags e Opções Principais |
| :--- | :--- | :--- |
| `plan` | Calcular DAG de conflitos e gerar **WavePlan** | `--repo <path>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--plan-source <auto\|plan\|specs>`, `--include-done`, `--dry-run`, `--output-dir <path>`, `--routing-file <path>` |
| `prepare` | Provisionar diretórios **Track Slot** e arquivos **LockManifest** para Wave K | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--antigravity-layout`, `--dynamic-worktrees`, `--headless`, `--dry-run`, `--routing-file <path>` |
| `claim-track` | Anexar **LockManifest** e **Track Context** a um worktree externo | `--repo <path>`, `--wave <K>`, `--track <id>`, `--worktree <path>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--headless` |
| `run-guide` | Exibir guia formatado **Two-Stage Assisted** para o operador na Wave K | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--antigravity-layout`, `--dynamic-worktrees`, `--routing-file <path>` |
| `verify-wave` | Auditar diffs, conformidade com **LockManifest**, **Scope Escalation**, **Pre-Merge AST Diff Gate** e **Run Manifest** | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--defer-ast-violations`, `--dynamic-worktrees` |
| `merge` | Merge de **Barrier Checkpoint** com **AST Registry Merger**, **Monotonic Status Merger**, **Checkpoint Quality Gate**, **Partial Barrier Merge** e **Run Manifest** | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--strict-gates`, `--skip-gates`, `--partial-merge` / `--no-partial-merge`, `--cleanup`, `--dry-run`, `--dynamic-worktrees` |
| `merge-status` | **Monotonic Status Merger** polimórfico autônomo (`sprint-status.yaml`, `tasks.md`, `issues.jsonl`) | `--base <file>`, `--ours <file>`, `--theirs <file>`, `--out <file>` |
| `check-lock` | Inspecionar permissão de modificação de arquivo via hook **Scope Guard** ativo | `--file <path>`, `--tool <name>` (imprime JSON formatado com `indent=2`) |
| `install-plugin` | Empacotar e instalar plugin portátil do Antigravity | `--target-dir <path>` (padrão `~/.gemini/config/plugins/sdd-parallel`) |
| `init-custom` | Assistente de onboarding para gerar `.parallel/custom-kit.yaml` | `--repo <path>`, `--specs-dir <dir>`, `--format <markdown\|yaml>`, `--test-cmd <cmd>`, `--non-interactive`, `--dry-run` |
| `autopilot` | Gerar ou executar comandos Depth-0 **WaveRunner** para Wave K | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--harness <antigravity\|claude-code\|codex>`, `--antigravity-layout`, `--execute`, `--routing-file <path>`, `--timeout <sec>`, `--auto-merge`, `--policy <single-shot\|cyclic-review>`, `--max-iterations <N>` |
| `abort-wave` | Executar **Wave Abort** antes do merge; redefinir slots fixos para `HEAD` (ou excluir branches dinâmicas) | `--repo <path>`, `--wave <K>`, `--dynamic-worktrees` |
| `rollback-wave` | **LIFO Wave Rollback** atômico de onda integrada com **Safety Backup Branch** | `--repo <path>`, `--wave <K>`, `--to-commit <hash>`, `--save-backup` / `--no-backup`, `--kit <auto\|kit>`, `--dynamic-worktrees` |
| `demo` | Executar demonstração offline autônoma de Merge-Bomb (`< 5s` por kit) | `--kit <bmad\|spec-kit\|gsd\|openspec\|beads\|custom\|all>`, `--stage <1\|2\|3\|4>`, `--keep-temp`, `--scaffold-only`, `--output-dir <path>` |
| `bench` | Executar backtest retrospectivo contra o modelo estático de conflitos **TaskNode** em histórico git ou demo | `--repo <path>`, `--since <rev>`, `--until <rev>`, `--demo`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--format <text\|json>`, `--output-file <path>` |
| `inspect` | Gerar e visualizar Wave Inspector HTML offline autônomo | `--repo <path>`, `--plan <path>`, `--output <path>`, `--open`, `--kit <auto\|kit>` |

### 4.11. Portas Externas de Cintura Estreita, `TaskStructuralSignals` e `Run Manifest` (ADR-0009)

De acordo com `ADR-0009`, o `sdd-parallel` impõe fronteiras estritas de cintura estreita entre o núcleo determinístico e sistemas externos de roteamento ou observabilidade:
1. **Zero LLM e Zero Inchaço FinOps no Núcleo:** O núcleo não contém tabelas de preços de modelos, fórmulas de custo de tokens em USD ou clientes de telemetria em rede. Sistemas externos de observabilidade consomem transcrições nativas do harness de forma independente e as correlacionam via **Run Manifest**.
2. **`TaskStructuralSignals` de Saída:** Cada **TaskNode** em `wave-plan.json` exporta métricas estáticas determinísticas de complexidade (`files_count`, `max_fan_in`, `touches_spine`, `ast_loc`, `conflict_degree`) calculadas por `BSPWaveScheduler.compute_structural_signals()`, que sistemas externos de roteamento usam para calcular seleções de agendamento ou de modelo.
3. **`Routing Override` de Entrada (`--routing-file`):** Sistemas externos de roteamento ou operadores fornecem sobrescritas por **TaskNode** `(effort, model, execution_mode)` via `--routing-file <routing-overrides.json>`, carregadas e validadas por `load_routing_overrides()` e aplicadas via `apply_routing_overrides()`, substituindo o fallback padrão **EffortTier** sem embutir roteadores ML no núcleo.
4. **`Run Manifest` de Saída:** Em `verify-wave`, `merge` e `autopilot --execute` (estritamente antes do reset do **Track Slot**), `harvest_wave_manifest()` grava `.parallel/wave-<K>-manifest.json` e `.parallel/run-manifest.json`, capturando SHAs de commit, arquivos alterados, entradas **ConflictEdge** prevenidas (`PreventedConflictEntry`) e metadados da sessão do executor **Track Worker** (`session_id`, timestamps, duração).

### 4.12. Subsistema Depth-0 `WaveRunner` e `TrackExecutionPolicy` (`src/sdd_parallel/runner.py`)

Quando `sdd-parallel autopilot --execute` é invocado, a execução é roteada por meio de `WaveRunner` (`src/sdd_parallel/runner.py`):
1. **Pre-Flight do Harness e Execução Concorrente:** `WaveRunner.run_wave()` verifica se a CLI do harness alvo (`agy`, `claude` ou `codex`) está no `PATH` (quando nenhum `invoker` customizado é injetado), constrói `TrackExecutionContext` por **WaveTrack** (incluindo `CLAUDE_CODE_SUBAGENT_EFFORT` para Claude Code) e executa as trilhas concorrentemente via `ThreadPoolExecutor` até uma barreira global.
2. **Imposição de Timeout na Árvore de Processos (`_run_harness_subprocess`):** Todo subprocesso é executado em um grupo de processos isolado (`CREATE_NEW_PROCESS_GROUP` no Windows; `start_new_session=True` em POSIX). Ao expirar `timeout_seconds`, toda a árvore de processos é encerrada (`taskkill /F /T /PID` no Windows; `os.killpg(..., SIGKILL)` em POSIX), retornando status `"TIMED_OUT"` com código de saída `124`.
3. **Artefato de Correlação de Sessão (`.tmp/runner-session.json`):** Ambas as políticas gravam `.tmp/runner-session.json` dentro de cada **Track Slot** (`session_id`, `harness`, `started_at`, `finished_at`, `duration_seconds`, `exit_code`, `policy`, `iterations_used`), que `harvest_wave_manifest()` captura no **Run Manifest**.
4. **Implementações Plugáveis de `TrackExecutionPolicy`:**
   - `SingleShotExecutionPolicy` (`--policy single-shot`, padrão): Invoca o **Track Worker** uma única vez via `_create_default_invoker` (`agy -p`, `claude -p` ou `codex exec`) usando o modelo de **Routing Override** ou `AutopilotLauncher.resolve_model_for_effort()`.
   - `BoundedCyclicReviewPolicy` (`--policy cyclic-review`): Implementa um loop iterativo de convergência `PreFlightGate -> Executor <-> Reviewer` limitado por `max_iterations` e `max_preflight_bounces` (retentativas de orçamento zero em falhas de comandos pre-flight), usando `IterationDirective` e `ReviewVerdict`, alternando para modo `"SUBTRACTIVE"` diante de divergência `"WHACK_A_MOLE"` / `"ADDITIVE_BLOAT"`, e gravando `.tmp/exhaustion-triage.json` ao esgotar o orçamento. Falha de modo fechado quando `reviewer_fn` é `None` (a ligação de revisor na CLI ainda não está configurada).
5. **Integração de Auto-Merge (`--auto-merge`):** Após coletar o **Run Manifest**, `WaveRunner.run_wave(..., auto_merge=True)` executa `verify_wave()` e `merge_wave(..., partial_merge=partial_merge)`, retornando `WaveRunSummary` com `merged_tracks`, `rejected_tracks` e `backup_branches`.

---

## 5. Modelos de Execução Paralela de Ondas no Google Antigravity e Agentes de IA

Embora plataformas modernas como o Google Antigravity suportem aninhamento de subagentes em até 10 níveis, as APIs de subagentes carecem de vinculação determinística de diretório **Track Slot** (`cwd`) e inflam a janela de contexto do orquestrador. Executar processos **Track Worker** como **processos independentes em `Depth 0` dentro de diretórios `Track Slot` isolados** preserva todo o orçamento de profundidade de subagentes para fluxos internos do **SDD Kit**, mantendo-se 100% agnóstico ao harness. Dois modelos operacionais suportados implementam esta arquitetura:

### 5.1. Modo A: `Two-Stage Assisted & Interactive Checkpoints` (Padrão Recomendado)

Fluxo de trabalho assistido com humano no circuito e checkpoints interativos:
1. **Checkpoint 1 (Confirmação do Plano):** O orquestrador constrói o **WavePlan**, exibe as alocações de **WaveTrack** e solicita aprovação do operador.
2. **Checkpoint 2 (Execução de Trilhas):**
   - O orquestrador provisiona diretórios permanentes **Track Slot** `track-a`, `track-b`, ..., `track-<id>` ($K = \text{max\_tracks}$) e gera `sdd-parallel run-guide`.
   - O operador abre os slots ativos no Antigravity IDE / Desktop v2 e dispara comandos nativos **Track Worker** em `Depth 0`:
     - **GitHub Spec Kit:** `/speckit.implement <task-id>`
     - **GSD:** `/gsd-execute-phase <phase-num>`
     - **OpenSpec:** `/openspec-apply <task-id>`
     - **Beads:** `bd update <task-id> --status in-progress`
     - **BMAD:** `/bmad-build <task-id>`
     - **Custom SDD Manifest:** template `worker_command` configurado (padrão `/custom-implement <task-id>`)
   - Diretórios permanentes **Track Slot** evitam poluição de diretórios (pegada $O(1)$) e eliminam erros de interface `Missing Folder`.
3. **Checkpoint 3 (`Barrier Checkpoint`):** Na sessão do orquestrador, `sdd-parallel merge --wave K --cleanup` integra commits de **Track Branch**, valida **LockManifest**, executa verificações do **Checkpoint Quality Gate** e reconcilia arquivos **Status Tracker**.

### 5.2. Modo B: `Multi-Window Autopilot` (Automação Alvo)

Orquestração automatizada sem digitação manual na CLI:
1. O orquestrador provisiona worktrees permanentes **Track Slot** (`track-<id>`).
2. `AutopilotLauncher` (`src/sdd_parallel/autopilot.py`) constrói comandos de inicialização para o harness alvo (`antigravity`, `claude-code`, `codex`) usando seleções de **Routing Override** ou o padrão **EffortTier** (`high` / `medium` / `low`).
3. Com `--execute`, `WaveRunner` (`src/sdd_parallel/runner.py`) executa a `TrackExecutionPolicy` configurada concorrentemente entre diretórios **Track Slot**, coleta `.tmp/runner-session.json` e fatos do **Run Manifest**, e opcionalmente executa `--auto-merge`.

### 5.3. Modo C: `In-Session Flat Dispatch` (Descontinuado / Apenas Fallback de Emergência)

Despachar subagentes dentro de uma única sessão de chat está **DEPRECATED / FALLBACK ONLY**. É reservado estritamente para ambientes restritos onde a execução multi-janela na IDE ou CLI externa é impossível, reconhecendo a ausência de isolamento de diretório **Track Slot** (`CWD`) e o esgotamento da janela de contexto em sessões pai de longa duração.

---

## 6. Mapeamento Domínio-Implementação

Cada termo canônico definido em [`GLOSSARY.md`](GLOSSARY.md) mapeia deterministicamente para símbolos de código, artefatos de runtime ou especificações planejadas da Epoch II:

| # | Termo Canônico | Módulo / Símbolo(s) | Artefato em Disco / Wire / CLI | Status |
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
| 16 | **Symbol Linking** | `ast_scanner.py` (`get_symbol_definitions`, `resolve_symbols_in_text`, `link_task_symbols`, `link_tasks`); `cli.py` (`_compute_repo_plan`) | Enriquece `write_files` (quando vazio) ou `impact_files` em `wave-plan.json` | `Implemented` |
| 17 | **Impact Radius** | `models.py` (`TaskNode.impact_files`); `crg_sidecar.py` (`CRGSidecarAdapter.compute_impact_files`); `ast_scanner.py` (`get_importers`) | `.code-review-graph/graph.db` (SQLite WAL), `wave-plan.json` (`impact_files`) | `Implemented` |
| 18 | **Namespace Token** | `models.py` (`TaskNode.namespace_tokens`, `ConflictType.NAMESPACE_COLLISION`); `ast_scanner.py` (`extract_namespace_tokens`) | `wave-plan.json` (`ns:ENV:*`, `ns:CLI:*`, `ns:ROUTE:*`) | `Implemented` |
| 19 | **Type-1 Collision** | `models.py` (`ConflictType.DIRECT_COLLISION`); `scheduler.py` (`build_edges`); `manifest.py` (`extract_prevented_conflicts`) | `wave-plan.json` (`direct_collision`), `.parallel/wave-inspector.html` | `Implemented` |
| 20 | **Type-2 Collision** | `scheduler.py` (`build_edges` A/C/D); `worktree.py` (`compute_track_port` E); `ast_diff_gate.py` (A/B/F/G/H); `benchmark.py` (A–H) | `wave-plan.json`, CLI `plan`, `verify-wave`, `bench --demo`, `demo` | `Implemented` *(B/E/F preditivo na Epoch II)* |
| 21 | **ConflictEdge** | `models.py` (`ConflictEdge`, `ConflictType`); `scheduler.py` (`build_edges`) | `wave-plan.json` (`edges[]`), `.parallel/wave-<K>-manifest.json` | `Implemented` |
| 22 | **Wave 0** | `models.py` (`WavePlan.wave_zero_blockers`); `SDDAdapterProtocol.check_wave_zero_blockers`; `cli.py` (`plan`, `prepare`) | `wave-plan.json` (`wave_zero_blockers[]`), `execution-plan-parallel.md` | `Implemented` |
| 23 | **WavePlan** | `models.py` (`WavePlan`); `scheduler.py` (`BSPWaveScheduler.schedule`, `reschedule_remaining_waves`); `inspector.py` (`inspect_plan`) | `.parallel/wave-plan.json`, `execution-plan-parallel.md`, `.parallel/wave-inspector.html`; CLI `plan`, `inspect` | `Implemented` |
| 24 | **Wave** | `models.py` (`Wave`); `worktree.py` (`prepare_wave`, `verify_wave`, `merge_wave`); `runner.py` (`WaveRunner.run_wave`) | `wave-plan.json` (`waves[]`), CLI `--wave <K>` | `Implemented` |
| 25 | **WaveTrack** | `models.py` (`WaveTrack`); `scheduler.py` (`schedule`, `reschedule_remaining_waves`) | `wave-plan.json` (`waves[].tracks[]`), CLI `claim-track --track` | `Implemented` |
| 26 | **Track Slot** | `worktree.py` (`WorktreeManager`, `worktree_path_for_track`, `_reset_worktree_slot`, `sync_environment`) | `.worktrees/track-<id>` (padrão) ou `~/.gemini/antigravity/worktrees/<Project>/track-<id>` (`--antigravity-layout`); CLI `prepare`, `claim-track` | `Implemented` |
| 27 | **Track Branch** | `worktree.py` (`branch_name_for_track`, `_merge_single_track_branch`); `manifest.py` (`TrackManifestEntry.branch`) | Branch Git `parallel/track-<id>` (ou `parallel/wave-<K>-track-<id>` com `--dynamic-worktrees`) | `Implemented` |
| 28 | **Track Worker** | `autopilot.py` (`AutopilotLauncher`); `runner.py` (`WaveRunner`, `_create_default_invoker`, `SingleShotExecutionPolicy`); `cli.py` (`run-guide`, `autopilot`) | CLI Depth-0 (`agy -p`, `claude -p`, `codex exec`), `<worktree>/.tmp/runner-session.json` | `Implemented` |
| 29 | **Track Context** | `worktree.py` (`render_track_context_md`, `inject_track_boundary`) | `<worktree>/.tmp/track-context.md`, `<worktree>/ACTIVE_TRACK.md` (em `info/exclude`) | `Implemented` |
| 30 | **LockManifest** | `models.py` (`LockManifest`); `worktree.py` (`build_lock_manifest`, `compute_track_port`); `hooks/blast_radius_guard.py` (`find_lock_manifest`) | `<worktree>/.parallel-lock.json` (em `info/exclude`), CLI `check-lock` | `Implemented` |
| 31 | **Scope Guard** | `hooks/blast_radius_guard.py` (`HookDecision`, `evaluate_tool_access`, `_evaluate_command_access`); `worktree.py` (`_apply_os_readonly_locks`); `plugin_installer.py` (`configure_claude_settings`) | `hooks.json` (`PreToolUse`), `.claude/settings.local.json`, SO `chmod a-w`; CLI `check-lock`, `install-plugin` | `Implemented` |
| 32 | **Scope Escalation** | `hooks/blast_radius_guard.py` (`record_scope_escalation`); `worktree.py` (`check_scope_escalations`, `defer_escalated_task`); `models.py` (`TaskStatus.ESCALATED_DEFERRED`) | `<worktree>/.tmp/scope-escalation.json`, `.parallel/escalations.json`, `wave-plan.json` reagendado | `Implemented` |
| 33 | **Barrier Checkpoint** | `worktree.py` (`verify_wave`, `merge_wave`, `_apply_adapter_state_on_merge`); `runner.py` (`run_wave(..., auto_merge=True)`) | `.parallel/state.json`, CLI `verify-wave`, `merge`, `autopilot --execute --auto-merge` | `Implemented` |
| 34 | **Pre-Merge AST Diff Gate** | `ast_diff_gate.py` (`run_pre_merge_ast_diff_gate`, `check_virtual_import_cycles`, `check_signature_and_default_drift`, `check_divergent_helper_duplication`, `check_dependency_manifest_collision`) | CLI `verify-wave [--defer-ast-violations]` | `Implemented` |
| 35 | **Checkpoint Quality Gate** | `models.py` (`Wave.checkpoint_gates`); `worktree.py` (`resolve_checkpoint_gates`, `_run_checkpoint_gates`) | `.parallel-config.json` / `pyproject.toml` (`checkpoint_gates`), detecção automática de stack; CLI `merge [--skip-gates \| --strict-gates]` | `Implemented` |
| 36 | **Monotonic Status Merger** | `status_merger.py` (`get_status_merger`, `merge_sprint_status_yaml`, `merge_markdown_task_checklists`, `merge_beads_issues_jsonl`, `merge_markdown_ticket_status`) | Merge 3-way de **Status Tracker** em `merge`; CLI `merge-status` | `Implemented` |
| 37 | **AST Registry Merger** | `registry_merger.py` (`is_python_registry_candidate`, `merge_python_additive_registry`) | Invocado em `merge` para Python `ADDITIVE_REGISTRY` (`__init__.py`, `cli.py`, `*/mcp/server.py`) | `Implemented` |
| 38 | **Partial Barrier Merge** | `worktree.py` (`PartialMergeOutcome`, `merge_wave`, `last_merge_outcome`); `runner.py` (`WaveRunSummary.partial_merge_used`) | `.parallel-config.json` (`partial_merge`), CLI `merge [--partial-merge \| --no-partial-merge]` | `Implemented` |
| 39 | **Culprit Isolation** | `worktree.py` (`WorktreeManager._isolate_culprit_tracks_sequentially`) | Invocado automaticamente em falha de `checkpoint_gates` em `merge` (`partial_merge=True`) | `Implemented` |
| 40 | **Barrier Feedback** | `models.py` (`BarrierFeedback`); `worktree.py` (`_save_barrier_feedback`, `load_barrier_feedback`, `_record_track_barrier_nack`) | `.parallel/barrier-feedback-<story_id>.json`, `<worktree>/.tmp/barrier-feedback.json`, injetado em `.tmp/track-context.md` | `Implemented` |
| 41 | **Safety Backup Branch** | `worktree.py` (`_preserve_failed_track_branch`, `WorktreeRollbackManager.rollback_wave`) | Branches Git `backup/wave-<K>-<track>-failed-<ts>` e `backup/wave-<K>-before-rollback-<ts>` | `Implemented` |
| 42 | **Wave Abort** | `worktree.py` (`WorktreeManager.abort_wave`, `WorktreeRollbackManager.abort_wave`); `cli.py` (`abort-wave`) | Redefine `parallel/track-*` para `HEAD`, limpa `wave-plan.json` e `barrier-feedback-*.json`; CLI `abort-wave` | `Implemented` |
| 43 | **LIFO Wave Rollback** | `worktree.py` (`LIFORollbackViolationError`, `rollback_wave`, `read_parallel_state`); `SDDAdapterProtocol.reset_tasks_status` | `.parallel/state.json`, `backup/wave-<K>-before-rollback-<ts>`; CLI `rollback-wave` | `Implemented` |
| 44 | **EffortTier** | `models.py` (`EffortTier`); `autopilot.py` (`_MODEL_MAP`, `resolve_model_for_effort`) | `wave-plan.json` (`effort`), `--effort` / `CLAUDE_CODE_SUBAGENT_EFFORT` | `Implemented` |
| 45 | **TaskStructuralSignals** | `models.py` (`TaskStructuralSignals`); `scheduler.py` (`compute_structural_signals`); `worktree.py` (`_track_merge_priority`) | `wave-plan.json` (`tasks[].structural_signals`) | `Implemented` |
| 46 | **Routing Override** | `models.py` (`RoutingOverride`); `manifest.py` (`load_routing_overrides`, `apply_routing_overrides`); `cli.py` (`--routing-file`) | JSON externo `routing-overrides.json`; CLI `--routing-file` em `plan`, `prepare`, `run-guide`, `autopilot` | `Implemented` |
| 47 | **TaskIntentVector** | *Planejado:* contrato `TaskIntentVector` | *Planejado:* `wave-plan.json` (`intent_vector`), CLI `--intent-file`, `--extractor` | `Planned (Epoch II)` |
| 48 | **Intent Collision Classifier** | *Planejado:* `IntentCollisionClassifier`, `ConflictType.INTENT_COLLISION` | *Planejado:* `predictions.json`, arestas `intent_collision` em `wave-plan.json` | `Planned (Epoch II)` |
| 49 | **Bounded Cyclic Review** | `runner.py` (`BoundedCyclicReviewPolicy`, `IterationDirective`, `ReviewVerdict`) | `.tmp/exhaustion-triage.json`, CLI `autopilot --policy cyclic-review --max-iterations` *(ligação de revisor na CLI planejada)* | `Implemented (Core) / Planned (CLI Wiring)` |
| 50 | **Run Manifest** | `manifest.py` (`WaveRunManifest`, `TrackManifestEntry`, `harvest_wave_manifest`, `save_wave_manifest`) | `.parallel/wave-<K>-manifest.json`, `.parallel/run-manifest.json`; emitido em `verify-wave`, `merge`, `autopilot --execute` | `Implemented` |
