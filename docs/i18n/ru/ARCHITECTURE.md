# 🏛️ SDD-Parallel — Архитектура системы (SSOT)

<p align="center">
  <b>🌐 Язык:</b>
  <a href="../../../ARCHITECTURE.md">English</a> |
  <a href="../zh-CN/ARCHITECTURE.md">简体中文</a> |
  <a href="../es/ARCHITECTURE.md">Español</a> |
  <a href="../pt-BR/ARCHITECTURE.md">Português (BR)</a> |
  <a href="../ja/ARCHITECTURE.md">日本語</a> |
  <a href="../ko/ARCHITECTURE.md">한국어</a> |
  <b>Русский</b>
</p>

**Версия:** 0.2.3  
**Статус:** Утверждённый архитектурный хребет (SSOT)

---

## 1. Обзор архитектурных модулей

Система `sdd-parallel` состоит из трёх слабосвязанных подсистем, объединённых канонической моделью графа **TaskNode** (`src/sdd_parallel/models.py`):

```mermaid
flowchart LR
    subgraph Adapters["Подсистема 1: Полиморфные Kit Adapter (SDDAdapterProtocol)"]
        A1["BMAD Adapter\n(v6 sprint-status.yaml & v7 initiative tickets.toml)"]
        A2["Spec Kit Adapter\n(.specify/specs/*/tasks.md + официальное расширение)"]
        A3["GSD Adapter\n(.planning/phases/*-PLAN.md + STATE.md)"]
        A4["OpenSpec Adapter\n(openspec/changes/*/tasks.md + заголовки v1.16+)"]
        A5["Beads Adapter\n(.beads/issues.jsonl + синхронизация dolt DB)"]
        A6["Custom Manifest Adapter\n(.parallel/custom-kit.yaml)"]
    end

    subgraph Engine["Подсистема 2: Гексагональный DAG-движок & Conflict Solver"]
        E1["ASTHotspotScanner\n(3-проходная эвристика & Symbol Linking)"]
        E2["CRGSidecarAdapter\n(code-review-graph v2.3.9 Взвешенный Call-Graph WAL)"]
        E3["BSPWaveScheduler\n(Жадный First-Fit WavePlan, K-треки, чекпоинты)"]
    end

    subgraph Actuation["Подсистема 3: Провайдер Track Slot, WaveRunner & Barrier Checkpoint"]
        W1["prepare / claim-track / WaveRunner\n(Track Slot track-<id> + In-Place Reset)"]
        W2["Three-Tier Scope Guard\n(PreToolUse + Terminal Guard + OS chmod a-w)"]
        W3["Barrier Checkpoint (verify-wave / merge)\n(Pre-Merge AST Diff Gate + Monotonic Status Merger + Checkpoint Quality Gate)"]
    end

    Adapters --> E1 & E2
    E1 & E2 --> E3
    E3 --> W1
    W1 --> W2 --> W3
```

### 1.1. Гексагональная архитектура адаптеров и протокол `SDDAdapterProtocol`

В соответствии с принципом Ports and Adapters (Hexagonal Architecture), ядро `sdd-parallel` взаимодействует со всеми **SDD Kit** фреймворками исключительно через строго типизированный контракт **Kit Adapter** — `SDDAdapterProtocol` (`src/sdd_parallel/adapters/__init__.py`). Ядро не содержит хардкода доменных путей или ветвлений под конкретные методологии:

```python
class SDDAdapterProtocol(Protocol):
    """Единый полиморфный контракт расширения для всех поддерживаемых SDD-фреймворков."""

    kit_id: str

    def __init__(self, repo_root: Path) -> None: ...

    def detect(self) -> bool:
        """Обнаружение маркеров присутствия данного SDD-фреймворка в репозитории."""
        ...

    def load_tasks(
        self,
        include_done: bool = False,
        plan_source: str = "auto",
    ) -> list[TaskNode]:
        """Парсинг артефактов дорожной карты/бэклога и конвертация в канонические TaskNode."""
        ...

    def reset_tasks_status(
        self,
        task_ids: Sequence[str],
        target_status: str = "ready-for-dev",
    ) -> None:
        """Полиморфный сброс TaskStatus при транзакционном LIFO Wave Rollback."""
        ...

    def cleanup_wave_artifacts(
        self,
        wave_id: int,
        task_ids: Sequence[str],
    ) -> None:
        """Удаление сгенерированных во время исполнения Wave временных спецификаций."""
        ...

    def check_wave_zero_blockers(self, wave: Wave | None = None) -> list[str]:
        """Проверка специфичных для фреймворка предусловий Wave 0 (Clean Git, контексты, чек-листы)."""
        ...

    def check_preflight_context_gate(self, wave: Wave) -> list[str]:
        """Проверка предкомпилированных контекстов Epic перед запуском параллельных WaveTrack."""
        ...

    def get_allowed_write_globs(self, track: WaveTrack) -> list[str]:
        """Список путей метаданных активного фреймворка, разрешённых для записи внутри Track Slot."""
        ...

    def get_forbidden_files(self, wave: Wave, track: WaveTrack) -> dict[str, str]:
        """Словарь защищаемых Protected Contract файлов и неизменяемых спецификаций."""
        ...

    def get_track_env_vars(self, track: WaveTrack) -> dict[str, str]:
        """Возвращает переменные окружения кита, пробрасываемые в исполнение WaveTrack."""
        ...

    def prepare_worktree_overlay(self, worktree_path: Path, track: WaveTrack) -> list[str]:
        """Записывает оверлейные файлы кита в Track Slot и возвращает записи для git info/exclude."""
        ...

    def verify_track_spec_scope(
        self,
        worktree_path: Path,
        track: WaveTrack,
        forbidden_files: dict[str, str],
    ) -> list[str]:
        """Проверяет ограничения скоупа на уровне спецификаций в Track Slot до слияния."""
        ...

    def render_worker_command(self, track: WaveTrack) -> str:
        """Команда запуска Track Worker для run-guide и режима Autopilot."""
        ...

    def default_artifacts_dir(self) -> Path:
        """Возвращает каталог по умолчанию для сгенерированных WavePlan и отчётов."""
        ...

    def get_status_files(self) -> list[str]:
        """Возвращает относительные пути файлов Status Tracker для Monotonic Status Merger."""
        ...

    def get_change_worktree(self, change_id: str) -> Path | None:
        """Возвращает назначенный фреймворком путь Track Slot для change_id, если задан."""
        ...

    def update_state_on_merge(
        self,
        wave_number: int,
        merged_task_ids: Sequence[str],
    ) -> Path | None:
        """Синхронизирует состояние/БД фреймворка после Barrier Checkpoint Волны K."""
        ...
```

### 1.2. Матрица разделения ответственности: Agnostic Core Engine vs Полиморфный **Kit Adapter**

Архитектурная граница между ядром и адаптерами строго разделяет парсинг **SDD Kit** и универсальное управление параллелизацией:

| Подсистема / Операция | Кто отвечает | Архитектурная роль и механизмы |
| :--- | :---: | :--- |
| **Парсинг артефактов и конвертация в `TaskNode`** | **Kit Adapter** | Знает форматы конкретного **SDD Kit** (YAML, Markdown чек-листы, JSONL, TOML). Преобразует элементы в канонические **TaskNode** (`write_files`, `read_files`, `depends_on`). |
| **Блокеры `Wave 0` и pre-flight гейты** | **Kit Adapter** | Проверяет готовность (`check_wave_zero_blockers`, `check_preflight_context_gate`): чистый статус Git, файлы контекста **Epic** в BMAD, гигиену чек-листов в Spec Kit. |
| **AST-классификация `FileRole` и `Symbol Linking`** | `Core Engine` | 3-проходный статический анализатор (`ASTHotspotScanner`): выделяет **Spine File**, **Additive Registry**, **Standard Module** и связывает символы с **Write Surface** / **Impact Radius**. |
| **Семантический `Impact Radius`** | `Core Engine` | Вычисляет взвешенный графовый **Impact Radius** ($W_A \cap I_B$) через `CRGSidecarAdapter` (`code-review-graph v2.3.9` WAL). |
| **Разбиение на `WavePlan` (BSP Scheduler)** | `Core Engine` | Детерминированный жадный `First-Fit` планировщик `BSPWaveScheduler`, формирующий бесконфликтные **WaveTrack** на каждую **Wave** со 100% покрытием **TaskNode** и ацикличностью Кана. |
| **Подготовка `Track Slot`** | `Core Engine` + **Kit Adapter** | Ядро выделяет постоянные **Track Slot** каталоги (`track-<id>`) и права ОС (`chmod a-w`). **Kit Adapter** поставляет `get_allowed_write_globs()` и `get_forbidden_files()`. |
| **Инструкции запуска `Track Worker`** | **Kit Adapter** | Формирует нативные команды воркеров (`/speckit.implement`, `/gsd-execute-phase`, `/openspec-apply`, `bd update`, `/bmad-build` или шаблон `worker_command` в `custom`). |
| **Трёхуровневый `Scope Guard`** | `Core Engine` | Обеспечивает `PreToolUse` хук, Terminal Guard перехват команд (`Bash`, `run_command`) и read-only блокировки ОС по **LockManifest**. |
| **Исполнение Depth-0 `WaveRunner`** | `Core Engine` | Запускает процессы **WaveTrack** параллельно (`SingleShotExecutionPolicy`, `BoundedCyclicReviewPolicy`) с таймаутами дерева процессов и корреляцией `.tmp/runner-session.json`. |
| **`Monotonic Status Merger`** | **Kit Adapter** + `Core` | Ядро оркеструет барьерное слияние; полурешёточный резолвер (`status_merger.py`) объединяет **Status Tracker** без маркеров конфликта. |
| **Пост-мердж согласованность состояния и БД** | **Kit Adapter** + `Core` | Полиморфный `update_state_on_merge()` синхронизирует встроенные БД (например, Beads Dolt DB через `bd import --allow-stale`) и монолитные журналы (`.planning/STATE.md`) сразу после 3-way merge. |
| **`LIFO Wave Rollback`** | `Core Engine` + **Kit Adapter** | Ядро создаёт **Safety Backup Branch** (`backup/wave-<K>-before-rollback-*`) и возвращает `HEAD`; **Kit Adapter** полиморфно сбрасывает **TaskStatus** через `reset_tasks_status()`. |

### 1.3. Сосуществование китов и Fail-Closed Ambiguity Guard

Реальные репозитории часто содержат артефакты сразу нескольких **SDD Kit** фреймворков (например, исторический `_bmad-output/` рядом с активным `.specify/` от GitHub Spec Kit, или OpenSpec RFC вместе с фазами GSD):
1. **Явный приоритет:** Флаг CLI `--kit <name>` или ключ `"default_kit"` в `.parallel-config.json` / `pyproject.toml` имеют абсолютный приоритет.
2. **Fail-Closed Ambiguity Guard (`kit="auto"`):** `get_adapter()` опрашивает каждый обнаруженный **Kit Adapter** через `load_tasks(include_done=False)`. Если незавершённые **TaskNode** найдены ровно у одного кита (`len(active_tasks) > 0`), он активируется автоматически; если незавершённые **TaskNode** присутствуют одновременно в двух или более фреймворках, `get_adapter()` завершается с ошибкой `AmbiguousMultiKitError` (код возврата `1` в CLI), требуя явного `--kit <name>` или `"default_kit"`.
3. **Диагностическая телеметрия:** После выбора активного кита `diagnose_multi_kit_coexistence()` выводит предупреждение о сосуществующих **SDD Kit** каталогах без остановки конвейера.
4. **Default-Deny периметр (`LockManifest`):** Изоляция записи внутри каждого **Track Slot** обеспечивается моделью default-deny через `allowed_write_globs` в `.parallel-lock.json` (ограничивая запись только **Write Surface** трека, `tests/**`, `.tmp/**` и `adapter.get_allowed_write_globs()`) в сочетании с явным списком `forbidden_files` для скоупа соседних **WaveTrack** и артефактов **Protected Contract**.

---

## 2. Математическая модель конфликтов и классификация файлов

Для каждого незавершённого **TaskNode** $T_i$ движок вычисляет:
- $W(T_i)$ — **Write Surface**: множество файлов, которые **TaskNode** создаёт или изменяет (`write_files`).
- $R(T_i)$ — **Read Surface**: множество файлов, которые **TaskNode** читает или импортирует как пререквизиты (`read_files`).
- $I(T_i)$ — **Impact Radius**: взвешенная окрестность зависимостей вокруг $W(T_i)$, вычисляемая через `CRGSidecarAdapter` (`code-review-graph v2.3.9`, метод `get_impact_radius_sql` с `resolution="direct"`, `min_impact_score=0.5`, коэффициент затухания $\gamma = 0.7$ по рёбрам `CALLS=1.0`, `INHERITS/IMPLEMENTS/OVERRIDES=0.9`, `TESTED_BY=0.8`, `IMPORTS_FROM=0.7`), дополнительно обогащаемая контекстными ссылками **Symbol Linking**.

### 2.1. Три класса `FileRole` в кодовой базе

1. **Spine File (`FileRole.SPINE`):**
   - Определения схем, контрактные спецификации (`is_contract_file()`), глобальные модели IR и последовательные цепочки миграций/схем (`SCHEMA_VERSION`, `auto_migrate`, `models.py`/`schema.py` или топологическая центральность $\text{In-Degree} \ge 5$).
   - **Правило:** **TaskNode**, разделяющие один **Spine File** в своей **Write Surface**, **никогда не планируются в одну Wave** и выстраиваются в строгую последовательную цепочку (`SPINE_ORDER`).
2. **Additive Registry (`FileRole.ADDITIVE_REGISTRY`):**
   - Точки входа верхнего уровня, куда разные фичи регистрируют независимые команды или экспорты (`cli.py` с `@app.command`, `mcp/server.py` с `@mcp.tool`, `__init__.py` с `__all__`).
   - *Архитектурный инвариант (ADR-0002):* Общие утилиты форматирования (`console.py`, `markdown.py`, `egress/`) строго исключены из **Additive Registry** и остаются **Standard Module** (`FileRole.STANDARD`).
   - **Правило:** **TaskNode**, пересекающиеся *только* по истинным **Additive Registry**, **могут исполняться параллельно** в отдельных **Track Slot** каталогах с инструкцией аддитивной вставки в **Track Context** (`.tmp/track-context.md`). Детерминированное 3-way слияние гарантировано для **Status Tracker** (`status_merger.py`). Python **Additive Registry** (`cli.py`, `__init__.py`, `*/mcp/server.py`) объединяются через **AST Registry Merger** (`registry_merger.py`: непересекающиеся импорты, `__all__` и ортогональные функции/команды верхнего уровня) с fail-closed откатом (`None` $\to$ **Partial Barrier Merge**) при мутации тел существующих функций или коллизии символов.
3. **Standard Module (`FileRole.STANDARD`):**
   - Обычные модули бизнес-логики, адаптеров, презентации и тестов.
   - **Правило:** Любое пересечение **Write Surface** $W(A) \cap W(B) \neq \emptyset$ порождает **Type-1 Collision**, если не доказана **Intra-File Function Isolation**: спецификации декларируют различные функции в `shared_function_notes`, а `ASTHotspotScanner.are_functions_isolated()` подтверждает существование обеих функций и отсутствие прямых или транзитивных внутрифайловых рёбер вызовов (`_has_isolated_function_scope`, с fail-closed отказом на `UNRESOLVED_CALL`). Файлы **Standard Module** никогда не исключаются из расчёта **Impact Radius**.

### 2.2. Трехпроходный AST-конвейер, `Symbol Linking` и экстрактор токенов (`ASTHotspotScanner`)

В соответствии с **Инвариантом 7 (Anti-Overfitting & Invariant-First Architecture)** роли файлов определяются динамически без хардкода имён проектов (`src/sdd_parallel/ast_scanner.py`):
1. **Проход 1 (Сигнатурный разбор и индексация символов):** Поиск ключевых слов миграций (`_SPINE_KEYWORDS = ("SCHEMA_VERSION", "auto_migrate", "_migrate_v")`) $\to$ `has_schema_version`, а также индексация классов, функций и заглавных констант верхнего уровня в `_symbols_to_files`.
2. **Проход 2 (Граф импортов и инспекция декораторов):** Обход узлов `Import`/`ImportFrom` для вычисления In-Degree (`len(meta.imported_by)`) и проверка `decorator_list` по токен-ограниченным подсказкам получателя (`_ROUTER_RECEIVER_HINTS` на `@app.command`, `@router.get`, `@mcp.tool` и т.д.; голые `@get`/`@register`/`@command` и не-роутерные получатели вроде `@cache_client.get` остаются `FileRole.STANDARD`).
3. **Проход 3 (Детерминированная классификация `SPINE > ADDITIVE_REGISTRY > STANDARD`):**
   - Тесты (`tests/`, `test_*.py`, `*_test.py`) $\to$ всегда `STANDARD`.
   - `SPINE`: сначала проверяется `is_contract_file(rel_path, self.contract_globs)` по `DEFAULT_CONTRACT_GLOBS` (`**/schemas/**`, `**/schema.py`, `**/models/**`, `**/migrations/**`, `**/versions/**`, `openapi.json`, `openapi.yaml`, `*.proto`), затем `has_schema_version == True`, имя файла в `{"models.py", "schema.py"}` или топологическая центральность $\text{In-Degree} \ge 5$.
   - **Spine Bucket (Класс C):** `DEFAULT_SPINE_BUCKET_GLOBS` (`**/migrations/**`, `**/versions/**`, `docs/adr/**`) через `extract_spine_bucket()` сериализуют параллельные **TaskNode**, создающие файлы с разными именами внутри одной упорядоченной директории.
   - `ADDITIVE_REGISTRY`: если `has_registry_decorators == True` $\lor$ имя файла в `{"cli.py", "__init__.py"}` $\lor$ `*/mcp/server.py`.
   - `STANDARD`: все остальные модули.
4. **Symbol Linking (`link_task_symbols` / `link_tasks`, инвариант Context-Read vs Target-Write):**
   - Разрешает имена классов, функций и констант, упомянутых в заголовке, описании и заметках **TaskNode**, в пути файлов репозитория без проверки `FileRole`.
   - Если **Write Surface** (`write_files`) изначально пуста (спецификация только на уровне символов), найденные файлы добавляются в `write_files` (с приоритетом символов из `title`).
   - Если `write_files` уже заполнена явно, дополнительно упомянутые символы из других файлов трактуются как зависимости чтения (Context-Read) и добавляются строго в **Impact Radius** (`impact_files`), обеспечивая проверку **Type-2 Collision** ($W_A \cap I_B \neq \emptyset$) без ложной **Spine File** сериализации.
5. **Экстрактор Namespace Token (Класс D):** `extract_namespace_tokens()` извлекает нормализованные CLI-флаги (`ns:CLI:--flag`), переменные окружения (`ns:ENV:VAR`) и HTTP-роуты (`ns:ROUTE:METHOD /path`) из описаний задач (отфильтровывая read-only секции и отрицательные оговорки) для перехвата межфайловых **Type-2 Collision**.
6. **Полиглотная граница:** Встроенный zero-dependency AST-парсинг (`ast_scanner.py`, `registry_merger.py`) нативно ориентирован на Python; для репозиториев на JS/TS, Go, Rust и Java планирование и барьерная безопасность опираются на `code-review-graph` (Tree-sitter), `DEFAULT_CONTRACT_GLOBS`, `DEPENDENCY_DRIFT` и **Partial Barrier Merge**.

### 2.3. Типы рёбер конфликтов (`ConflictEdge`)

1. **`EXPLICIT_DEP` (Направленное ребро $A \to B$):** Явная зависимость из дорожной карты или потока данных. Задача $B$ исполняется в волне $\text{wave}(B) > \text{wave}(A)$.
2. **`SPINE_ORDER` (Направленное ребро $A \to B$):** Последовательная цепочка модификации **Spine File** или общего **Spine Bucket** (`extract_spine_bucket()`, Класс C — например, миграции БД `005_a.sql` и `005_b.sql`).
3. **`DIRECT_COLLISION` (Ненаправленное ребро **Type-1 Collision** $A \leftrightarrow B$):** $W(A) \cap W(B) \setminus \text{AdditiveRegistries} \neq \emptyset$ вне **Intra-File Function Isolation**. Задачи $A$ и $B$ не могут разделять одну **Wave** ($\text{wave}(A) \neq \text{wave}(B)$).
4. **`SEMANTIC_COLLISION` (Ненаправленное ребро **Type-2 Collision** $A \leftrightarrow B$):** $(W(A) \cap I(B)) \cup (W(B) \cap I(A)) \neq \emptyset$. Задача $A$ изменяет модуль внутри **Impact Radius** задачи $B$.
5. **`NAMESPACE_COLLISION` (Ненаправленное ребро **Type-2 Collision** $A \leftrightarrow B$, Класс D):** Пересечение **Namespace Token** (`ns:CLI:*`, `ns:ENV:*`, `ns:ROUTE:*`) в разных файлах.

---

## 3. Схемы ключевых артефактов

### 3.1. Контракт `Track Context` (`.tmp/track-context.md` и `ACTIVE_TRACK.md`)

Генерируется командой `sdd-parallel prepare --wave K` внутри каждого **Track Slot** и передаётся в контекст **Track Worker** (а `ACTIVE_TRACK.md` выступает IDE HUD, скрытым через `git info/exclude`):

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

### 3.2. Манифест `LockManifest` (`.parallel-lock.json`)

Машиночитаемый периметр безопасности в корне каждого **Track Slot**, разбираемый хуками `PreToolUse` **Scope Guard** за суб-миллисекундное время (сериализованная схема сохраняет wire-ключ `"stories"` для обратной совместимости):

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

## 4. Технические механизмы неинвазивной интеграции и поддержка 6 китов

### 4.1. Неинвазивная синхронизация окружения и чистота рабочего дерева

Чтобы процессы **Track Worker** начинали работу с `git status --porcelain == ""` во всех 6 **SDD Kit** фреймворках:
1. **Track Context** записывается в `.tmp/track-context.md` и `ACTIVE_TRACK.md` (`.tmp/` в `.gitignore`, `ACTIVE_TRACK.md` в `git info/exclude`).
2. **LockManifest** сохраняется в `.parallel-lock.json` (скрыт через `.gitignore` / `git info/exclude`).
3. **Синхронизация окружения (`sync_environment()`):** Во время `prepare_wave()` тяжёлые директории зависимостей (`.venv`, `node_modules`, `.cache`) и файлы окружения (`.env`, `.env.local`, `.env.development`) линкуются или копируются из `repo_root` в **Track Slot** и добавляются в `.git/worktrees/<worktree-name>/info/exclude`.
4. **Оверлеи китов:** Специфичные файлы фреймворков (например, `_bmad/custom/bmad-build.user.toml` для BMAD или инъекция `SPECIFY_FEATURE` для GitHub Spec Kit) изолируются через `info/exclude`.
5. Во всех 6 фреймворках `git status --porcelain` остаётся **100% чистым**, исключая аварийные остановки проверочных скриптов и загрязнение диффа.

### 4.2. Валидация контрактов `Wave 0` и блокировка `Protected Contract`

Перед началом планирования или исполнения **Wave** `sdd-parallel` проверяет готовность **Wave 0** и замораживает артефакты **Protected Contract** (`get_forbidden_files()`):
- **GitHub Spec Kit:** Валидирует `.specify/specs/**/tasks.md` и поставляет официальное расширение (`extension.yml` и `commands/`). Блокирует `.specify/memory/constitution.md`, `.specify/feature.json`, `spec.md`, `plan.md` и `data-model.md`.
- **GSD (Get Shit Done):** Читает фазовые планы `.planning/phases/*-PLAN.md` в режиме Artifact Hijack, блокируя `.planning/STATE.md`, `.planning/ROADMAP.md`, `.planning/PROJECT.md` и `.planning/REQUIREMENTS.md`.
- **OpenSpec:** Читает пропозалы `openspec/changes/*/tasks.md` с поддержкой закрывающих хэшей CommonMark (`## Title ##`, v1.16.1 `#2205`), блокируя `openspec/project.md`, `openspec/specs/**`, `openspec/config.yaml`, `.openspec.yaml` и каталоги соседних изменений.
- **Beads:** Парсит `.beads/issues.jsonl` (или `beads.jsonl`), блокируя `.beads/config.yaml`, с автоматической синхронизацией Dolt DB при слиянии через `bd import --allow-stale`.
- **BMAD Method:** Поддерживает артефакты v6 и нативные деревья инициатив v7 (`tickets.toml`, `story-*-plan.md`, маппинг статуса `built` в `REVIEW`); **Wave 0** / pre-flight гейты проверяют скомпилированные `epic-<N>-context.md` в v6 или неизменность `tickets.toml` в v7.
- **Custom SDD Manifest:** Читает декларативные манифесты `.parallel/custom-kit.yaml`, инициализированные через `sdd-parallel init-custom`, блокируя пути, перечисленные в `forbidden_files`.

### 4.3. Вычисление семантического `Impact Radius` через `CRGSidecarAdapter`

Для перехвата рисков **Type-2 Collision** без дестабилизации рабочего окружения:
1. **Привязка к корню основного репозитория:** `CRGSidecarAdapter` инициализирует `code-review-graph v2.3.9` с `main_repo_root`, транслируя относительные пути worktree для исключения `GraphRootMismatchError`.
2. **Совместимость с режимом WAL:** Поскольку `get_impact_radius_sql` создаёт временные таблицы (`CREATE TEMP TABLE _impact_seeds`), подключения работают в штатном режиме SQLite WAL из процесса оркестратора (`.code-review-graph/graph.db`).
3. **Подавление шума Tree-Sitter:** Запросы задают `resolution="direct"` и `min_impact_score=0.5`, отсекая неразрешённые полиморфные вызовы методов.

### 4.4. Полиморфный `Monotonic Status Merger`

На **Barrier Checkpoint** (`sdd-parallel merge --wave K`) прогрессия **Status Tracker** объединяется детерминированно во всех фреймворках (`status_merger.py` через `get_status_merger()`):
1. **BMAD (`sprint-status.yaml`, `stories.yaml`, `story-*-plan.md`):** Монотонная полурешётка рангов:
   $$\text{Rank}: \quad \texttt{backlog} (0) < \texttt{ready-for-dev} (1) < \texttt{in-progress} (2) < \texttt{review / built} (3) < \texttt{done / dropped} (4)$$
   Выбирает $\max(\text{rank}(base), \text{rank}(ours), \text{rank}(theirs))$ с сохранением форматирования и комментариев YAML; `merge_markdown_ticket_status()` объединяет frontmatter-поля `status:` в Markdown.
2. **GitHub Spec Kit и OpenSpec (`tasks.md` чек-листы Markdown):** `merge_markdown_task_checklists(base, ours, theirs)` сопоставляет пункты `- [ ] <id>: <desc>` или `- [ ] <desc>`. Задача помечается выполненной `[x]`, если завершена хотя бы в одной ветке ($\max(\text{todo}, \text{done}) = \text{done}$).
3. **Beads (`.beads/issues.jsonl`):** `merge_beads_issues_jsonl(base, ours, theirs)` потоково читает JSONL, сопоставляет записи по `id` и монотонно продвигает статус (`open < in-progress < closed`).
4. **GSD Post-Merge Commit:** Агрегирует завершённые задачи фазы через `update_state_on_merge()` и фиксирует обновлённое состояние в `.planning/STATE.md`.
5. **Custom Manifest:** `status_ranks` в `.parallel/custom-kit.yaml` сопоставляет пользовательские строки статусов каноническим **TaskStatus** при вызове `CustomManifestAdapter.load_tasks()`; на этапе **Barrier Checkpoint** `get_status_merger()` выбирает подходящий 3-way мерджер по пути/расширению файла (YAML `sprint-status`, Markdown `tasks.md` / ticket-файлы или Beads `.jsonl`) без прямого чтения `custom-kit.yaml`.
6. **Защита от UTF-8 BOM (`utf-8-sig`):** Весь ввод-вывод файлов **Status Tracker** и конфигов использует `utf-8-sig`, нейтрализуя невидимые маркеры BOM Windows PowerShell (`\ufeff`).

### 4.5. Постоянные каталоги `Track Slot` (`track-<id>`) и In-Place Reset ($O(1)$ Footprint, ADR-0003)

Вместо пересоздания каталогов на каждую **Wave** оркестратор выделяет фиксированный пул из $K = \text{max\_tracks}$ постоянных **Track Slot** каталогов (`track-a`, `track-b`, ..., `track-<id>`):
- **Раскладка по умолчанию (`layout="local"`):** Слоты создаются внутри репозитория в `.worktrees/<track_id>`. Флаг `--antigravity-layout` размещает слоты в `~/.gemini/antigravity/worktrees/<Project>/<track_id>` со ссылками junction/symlink в `.worktrees/<track_id>`.
- **Git 2.48 Worktree Guard:** Провижининг строго передаёт `git -c worktree.useRelativePaths=false worktree add ...` с абсолютными путями, предотвращая запись `extensions.relativeWorktrees` в `.git/config` для контейнеров с Git `< 2.48`.
- **In-Place Reset:** При переходе между **Wave** каталоги остаются на диске, исключая ошибки `Missing Folder` в окнах IDE. Каждый **Track Slot** атомарно переключает свой **Track Branch** через:
  ```powershell
  git checkout -B parallel/<track_id> <resolved_base> ; git clean -fd
  ```

### 4.6. Трёхуровневый `Scope Guard` и динамическая `Scope Escalation`

1. **Уровень 1 (PreToolUse Hook & Песочница Claude Code):** Перехватывает инструменты мутации файлов (`write_to_file`, `replace_file_content`, `multi_replace_file_content`, `write_file`, `edit_file`, `Write`, `Edit`, `MultiEdit`, `NotebookEdit`) и исполнения команд по `.parallel-lock.json` (`blast_radius_guard.py`). Автоматически настраивает `.claude/settings.local.json` с `"permissions": {"blockWritesOutsideWorkingDirectories": true}` (маскируется через `info/exclude`).
2. **Уровень 2 (Terminal Guard):** Перехватывает shell-инструменты (`Bash`, `bash`, `run_command`, `execute_command`, `cmd`, `powershell`, `terminal`, `Terminal`) и блокирует попытки обхода (`>`, `>>`, `sed -i`, `rm`, `mv`, `cp`, `tee`, `Set-Content`, `Out-File`, паттерны `python open`), затрагивающие `forbidden_files` или пути вне `allowed_write_globs`.
3. **Уровень 3 (Read-Only блокировки ОС):** Применяет права файловой системы (`chmod a-w`) к `forbidden_files` вместе с `git config core.fileMode false` (права ОС не видны Git, сохраняя чистоту статуса).
4. **Протокол динамической `Scope Escalation`:** Когда stdin-хук `PreToolUse` блокирует мутацию (`record_escalation=True`), `record_scope_escalation()` записывает запрос в `<worktree>/.tmp/scope-escalation.json`. На шаге `verify-wave` метод `check_scope_escalations()` собирает запросы, `defer_escalated_task()` расширяет **Write Surface** **TaskNode** (`ESCALATED_DEFERRED`), удаляет задачу из текущей **Wave**, перепланирует оставшуюся работу через `BSPWaveScheduler.reschedule_remaining_waves()` и сохраняет историю в `.parallel/escalations.json`.
5. **Контрольный гейт (`verify_wave`):** Многокоммитный аудит `git diff $(git merge-base HEAD HEAD_track)...HEAD` до слияния.

### 4.7. Движок `Wave Abort` и `LIFO Wave Rollback`

- **`abort-wave --wave K` (**Wave Abort**):** В режиме по умолчанию (`fixed_slots=True`) сбрасывает ветки **Track Slot** (`parallel/track-*`) на месте к `HEAD` репозитория без изменения `master`; с `--dynamic-worktrees` удаляет временные папки и ветки `parallel/wave-*`. Очищает устаревшие `.parallel/wave-plan.json` и `.parallel/barrier-feedback-*.json`.
- **`rollback-wave --wave K [--save-backup]` (**LIFO Wave Rollback**):**
  - Строго проверяет порядок LIFO по `.parallel/state.json` (откатить можно только последнюю подмерженную **Wave**; иначе выбрасывается `LIFORollbackViolationError`).
  - Создаёт неизменяемую **Safety Backup Branch** `backup/wave-<K>-before-rollback-<timestamp>`.
  - Атомарно возвращает `master` к до-барьерному коммиту (`--to-commit` или сохранённый `pre_merge_head`).
  - Полиморфно сбрасывает **TaskStatus** (`reset_tasks_status`) во всех 6 **Kit Adapter** реализациях и удаляет артефакты волны (`cleanup_wave_artifacts`).

### 4.8. `Pre-Merge AST Diff Gate`, `Checkpoint Quality Gate` и `Partial Barrier Merge`

- **Универсальный резолвер гейтов (`resolve_checkpoint_gates`):**
  1. *Приоритет 1:* `.parallel-config.json` (`checkpoint_gates: [...]`).
  2. *Приоритет 2:* `pyproject.toml` (`[tool.sdd-parallel].checkpoint_gates`).
  3. *Приоритет 3:* Автоопределение стека (Python `pytest/ruff/mypy`, Node/TS `npm test`, Rust `cargo test`, Go `go test ./...`).
- **Устойчивость к пустым сьютам (`_is_no_tests_collected`):** Код выхода 5 в pytest (`NO_TESTS_COLLECTED`) или `"no test files found"` не ломает слияние без флага `--strict-gates`.
- **Pre-Merge AST Diff Gate (`ast_diff_gate.py`):** Выполняется в `WorktreeManager.verify_wave()` при наличии `>= 2` активных **Track Slot** до `git merge`. Перехватывает виртуальные циклы импортов (Tarjan SCC, Класс G), дрейф сигнатур/дефолтов/констант относительно `merge-base` (Классы A/B), дубликаты новых хелперов по нормализованным AST-шинглам (Jaccard $\ge 0.75$, Класс F) и одновременные правки манифестов/lock-файлов (Класс H). При любых находках AST `ERROR` `verify_wave()` **безусловно** вызывает `_record_track_barrier_nack()`, создавая **Safety Backup Branch** и записывая **Barrier Feedback** (`.parallel/barrier-feedback-<story_id>.json` и `<worktree>/.tmp/barrier-feedback.json`); флаг `--defer-ast-violations` дополнительно переносит нарушивший **WaveTrack** в последующую **Wave** через `defer_escalated_task()` и фиксирует запись в `.parallel/escalations.json`.
- **Partial Barrier Merge (по умолчанию) и строгий атомарный откат (`--no-partial-merge`):** CLI `sdd-parallel merge --wave K` по умолчанию использует `partial_merge=True` (с упорядочением по `TaskStructuralSignals` через `_track_merge_priority()`): здоровые **Track Branch** коммиты ложатся инкрементально на чистую `master`, а конфликтующие или провалившие гейт **WaveTrack** изолируются детерминированной **Culprit Isolation** (`_isolate_culprit_tracks_sequentially()`), сохраняются на **Safety Backup Branch** (`backup/wave-<K>-<track>-failed-<ts>`), фиксируются в **Barrier Feedback** и перепланируются через `BSPWaveScheduler.reschedule_remaining_waves()`. Передача `--no-partial-merge` принудительно включает строгий транзакционный откат «всё или ничего» (`git merge --abort` + `git reset --hard pre_merge_head`).

### 4.9. Автономная офлайн-демонстрация Merge-Bomb (`sdd-parallel demo`)

Автономная команда `sdd-parallel demo [--kit {bmad,spec-kit,gsd,openspec,beads,custom,all}] [--stage {1,2,3,4}] [--keep-temp]` создаёт временный репозиторий и проверяет планирование, изоляцию, **AST Registry Merger** и живой **Checkpoint Quality Gate** офлайн без LLM-ключей и сети (`< 5s` на кит):
1. Классификация `FileRole` (`SPINE`, `ADDITIVE_REGISTRY`, `STANDARD`).
2. Детекция **Type-2 Collision** ($W_{1-2} \cap I_{2-1} \neq \emptyset$), предотвращающая merge-бомбы.
3. Выделение постоянных **Track Slot**, срабатывание **Scope Guard** и проверка чистоты статуса Git.
4. Слияние на **Barrier Checkpoint** и монотонное 3-way согласование **Status Tracker**.
5. `--kit all` последовательно проверяет 5 встроенных китов (`bmad`, `spec-kit`, `gsd`, `openspec`, `beads`) со сводкой `5/5 SDD KITS VERIFIED`, а `--kit custom` отдельно валидирует синтетический сценарий **CustomManifestAdapter**. `--stage 1..4` запускает отдельные этапы в макете Callout-First.

### 4.10. Полный справочник команд и флагов CLI

| Команда | Назначение | Ключевые флаги и параметры |
| :--- | :--- | :--- |
| `plan` | Расчёт DAG конфликтов и формирование **WavePlan** | `--repo <path>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--plan-source <auto\|plan\|specs>`, `--include-done`, `--dry-run`, `--output-dir <path>`, `--routing-file <path>` |
| `prepare` | Подготовка **Track Slot** и **LockManifest** для Wave K | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--antigravity-layout`, `--dynamic-worktrees`, `--headless`, `--dry-run`, `--routing-file <path>` |
| `claim-track` | Прикрепление **LockManifest** и **Track Context** к внешнему worktree | `--repo <path>`, `--wave <K>`, `--track <id>`, `--worktree <path>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--headless` |
| `run-guide` | Вывод таблицы **Two-Stage Assisted** для Wave K | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--antigravity-layout`, `--dynamic-worktrees`, `--routing-file <path>` |
| `verify-wave` | Аудит диффов, соблюдения **LockManifest**, **Scope Escalation**, **Pre-Merge AST Diff Gate** и **Run Manifest** | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--defer-ast-violations`, `--dynamic-worktrees` |
| `merge` | Слияние **Barrier Checkpoint** с **AST Registry Merger**, **Monotonic Status Merger**, **Checkpoint Quality Gate**, **Partial Barrier Merge** и **Run Manifest** | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--strict-gates`, `--skip-gates`, `--partial-merge` / `--no-partial-merge`, `--cleanup`, `--dry-run`, `--dynamic-worktrees` |
| `merge-status` | Автономный полиморфный **Monotonic Status Merger** (`sprint-status.yaml`, `tasks.md`, `issues.jsonl`) | `--base <file>`, `--ours <file>`, `--theirs <file>`, `--out <file>` |
| `check-lock` | Проверка разрешения на запись через активный **Scope Guard** хук | `--file <path>`, `--tool <name>` (вывод JSON с `indent=2`) |
| `install-plugin` | Сборка и установка портативного плагина Antigravity | `--target-dir <path>` (по умолчанию `~/.gemini/config/plugins/sdd-parallel`) |
| `init-custom` | Мастер генерации `.parallel/custom-kit.yaml` | `--repo <path>`, `--specs-dir <dir>`, `--format <markdown\|yaml>`, `--test-cmd <cmd>`, `--non-interactive`, `--dry-run` |
| `autopilot` | Генерация или запуск команд Depth-0 **WaveRunner** для Wave K | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--harness <antigravity\|claude-code\|codex>`, `--antigravity-layout`, `--execute`, `--routing-file <path>`, `--timeout <sec>`, `--auto-merge`, `--policy <single-shot\|cyclic-review>`, `--max-iterations <N>` |
| `abort-wave` | Выполнение **Wave Abort** до слияния; сброс постоянных слотов к `HEAD` (или удаление динамических веток) | `--repo <path>`, `--wave <K>`, `--dynamic-worktrees` |
| `rollback-wave` | Атомарный **LIFO Wave Rollback** с **Safety Backup Branch** | `--repo <path>`, `--wave <K>`, `--to-commit <hash>`, `--save-backup` / `--no-backup`, `--kit <auto\|kit>`, `--dynamic-worktrees` |
| `demo` | Запуск автономной офлайн-демонстрации Merge-Bomb (`< 5s` на кит) | `--kit <bmad\|spec-kit\|gsd\|openspec\|beads\|custom\|all>`, `--stage <1\|2\|3\|4>`, `--keep-temp`, `--scaffold-only`, `--output-dir <path>` |
| `bench` | Ретроспективный бэктест модели конфликтов **TaskNode** по истории Git или демо | `--repo <path>`, `--since <rev>`, `--until <rev>`, `--demo`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--format <text\|json>`, `--output-file <path>` |
| `inspect` | Генерация и открытие автономного HTML Wave Inspector | `--repo <path>`, `--plan <path>`, `--output <path>`, `--open`, `--kit <auto\|kit>` |

### 4.11. Узкие внешние порты, `TaskStructuralSignals` и `Run Manifest` (ADR-0009)

В соответствии с `ADR-0009`, `sdd-parallel` поддерживает строгие узкие порты между детерминированным ядром и внешними системами маршрутизации и наблюдаемости:
1. **Zero LLM & Zero FinOps Bloat в ядре:** В ядре отсутствуют таблицы цен моделей, формулы стоимости токенов в USD и сетевые клиенты телеметрии. Внешние системы наблюдаемости независимо обрабатывают нативные транскрипты харнессов и связывают их через **Run Manifest**.
2. **Исходящий порт `TaskStructuralSignals`:** Каждый **TaskNode** в `wave-plan.json` экспортирует детерминированные метрики статической сложности (`files_count`, `max_fan_in`, `touches_spine`, `ast_loc`, `conflict_degree`), вычисляемые в `BSPWaveScheduler.compute_structural_signals()`, которые внешние системы маршрутизации используют при подборе моделей или расписаний.
3. **Входящий порт `Routing Override` (`--routing-file`):** Внешние системы маршрутизации или оператор передают по-задачные переопределения `(effort, model, execution_mode)` через `--routing-file <routing-overrides.json>`, которые валидируются в `load_routing_overrides()` и применяются через `apply_routing_overrides()`, перекрывая базовый фолбэк **EffortTier** без встраивания ML-моделей в ядро.
4. **Исходящий порт `Run Manifest`:** В командах `verify-wave`, `merge` и `autopilot --execute` (строго до сброса **Track Slot**) `harvest_wave_manifest()` записывает `.parallel/wave-<K>-manifest.json` и `.parallel/run-manifest.json`, фиксируя SHA коммитов, изменённые файлы, предотвращённые **ConflictEdge** (`PreventedConflictEntry`) и метаданные сессии **Track Worker** (`session_id`, временные метки, длительность).

### 4.12. Подсистема Depth-0 `WaveRunner` и `TrackExecutionPolicy` (`src/sdd_parallel/runner.py`)

При вызове `sdd-parallel autopilot --execute` исполнение направляется в `WaveRunner` (`src/sdd_parallel/runner.py`):
1. **Pre-Flight проверка харнесса и параллельный запуск:** `WaveRunner.run_wave()` проверяет доступность CLI харнесса (`agy`, `claude` или `codex`) в `PATH` (если не передан пользовательский `invoker`), собирает `TrackExecutionContext` для каждого **WaveTrack** (включая `CLAUDE_CODE_SUBAGENT_EFFORT` для Claude Code) и запускает треки конкурентно через `ThreadPoolExecutor` до общего барьера.
2. **Таймаут дерева процессов (`_run_harness_subprocess`):** Каждый подпроцесс запускается в изолированной группе процессов (`CREATE_NEW_PROCESS_GROUP` в Windows; `start_new_session=True` в POSIX). При истечении `timeout_seconds` завершается всё дерево процессов (`taskkill /F /T /PID` в Windows; `os.killpg(..., SIGKILL)` в POSIX), возвращая статус `"TIMED_OUT"` с кодом `124`.
3. **Артефакт корреляции сессии (`.tmp/runner-session.json`):** Обе политики записывают `.tmp/runner-session.json` внутри **Track Slot** (`session_id`, `harness`, `started_at`, `finished_at`, `duration_seconds`, `exit_code`, `policy`, `iterations_used`), откуда эти факты забирает `harvest_wave_manifest()` в **Run Manifest**.
4. **Подключаемые реализации `TrackExecutionPolicy`:**
   - `SingleShotExecutionPolicy` (`--policy single-shot`, по умолчанию): Однократный запуск **Track Worker** через `_create_default_invoker` (`agy -p`, `claude -p` или `codex exec`) с использованием модели из **Routing Override** или `AutopilotLauncher.resolve_model_for_effort()`.
   - `BoundedCyclicReviewPolicy` (`--policy cyclic-review`): Итеративная машина состояний `PreFlightGate -> Executor <-> Reviewer`, ограниченная `max_iterations` и `max_preflight_bounces` (бесплатные повторы при падении preflight-команд), с `IterationDirective` и `ReviewVerdict`, переключением в режим `"SUBTRACTIVE"` при осцилляциях `"WHACK_A_MOLE"` / `"ADDITIVE_BLOAT"` и записью `.tmp/exhaustion-triage.json` при исчерпании бюджета. Завершается отказом (fail-closed), если `reviewer_fn` не задан (CLI-подключение ревьюера ещё не сконфигурировано).
5. **Интеграция авто-слияния (`--auto-merge`):** После сборки **Run Manifest** вызов `WaveRunner.run_wave(..., auto_merge=True)` выполняет `verify_wave()` и `merge_wave(..., partial_merge=partial_merge)`, возвращая `WaveRunSummary` с полями `merged_tracks`, `rejected_tracks` и `backup_branches`.
6. **Декларативный реестр харнесов и 3-уровневая CI-пирамида (`src/sdd_parallel/harnesses.py`):** Все конфигурации Depth-0 харнесов (`HARNESS_REGISTRY`, `HarnessSpec`, `build_harness_launch()`, `provision_worktree_harnesses()`) централизованы со строгим разделением схем хуков (нативный Antigravity `hooks.json`, Claude `.claude/settings.local.json`, Codex `.codex/hooks.json` с перехватом `apply_patch`/`shell`/`exec_command`/`notebook_edit` в `blast_radius_guard.py` и `stdin=subprocess.DEVNULL` в подпроцессах). Верификация разделена на 3 гейта: `Gate T1` (быстрые оффлайн PR-тесты), `Gate T2` (`.github/workflows/harness-integration.yml` против локальных stdlib mock API для `CI-Certified` драйверов) и `Gate T3` (`validate_contract()` для `Contract-Verified` драйверов).

---

## 5. Модели исполнения параллельных волн в Google Antigravity и AI-агентах

Хотя современные платформы (включая Google Antigravity) поддерживают вложенность субагентов до 10 уровней, API субагентов не обеспечивают детерминированную привязку каталога **Track Slot** (`cwd`) и переполняют контекстное окно оркестратора. Исполнение процессов **Track Worker** как независимых **`Depth 0` процессов в изолированных каталогах `Track Slot`** сохраняет весь бюджет глубины субагентов для внутренних процессов **SDD Kit** и обеспечивает 100% независимость от харнесса. Эту архитектуру реализуют две основные модели:

### 5.1. Модель A: `Two-Stage Assisted & Interactive Checkpoints` (Рекомендованный стандарт)

Полуавтоматический конвейер с интерактивными чекпоинтами оператора:
1. **Чекпоинт 1 (Подтверждение плана):** Оркестратор строит **WavePlan**, отображает распределение **WaveTrack** и запрашивает подтверждение оператора.
2. **Чекпоинт 2 (Исполнение треков):**
   - Оркестратор разворачивает постоянные **Track Slot** каталоги `track-a`, `track-b`, ..., `track-<id>` ($K = \text{max\_tracks}$) и формирует `sdd-parallel run-guide`.
   - Оператор открывает активные слоты в Antigravity IDE / Desktop v2 и запускает нативные команды **Track Worker** на уровне `Depth 0`:
     - **GitHub Spec Kit:** `/speckit.implement <task-id>`
     - **GSD:** `/gsd-execute-phase <phase-num>`
     - **OpenSpec:** `/openspec-apply <task-id>`
     - **Beads:** `bd update <task-id> --status in-progress`
     - **BMAD:** `/bmad-build <task-id>`
     - **Custom SDD Manifest:** настроенный шаблон `worker_command` (по умолчанию `/custom-implement <task-id>`)
   - Постоянные **Track Slot** каталоги предотвращают накопление мусора ($O(1)$ Footprint) и ошибки `Missing Folder`.
3. **Чекпоинт 3 (`Barrier Checkpoint`):** В сессии оркестратора `sdd-parallel merge --wave K --cleanup` интегрирует коммиты **Track Branch**, проверяет **LockManifest**, запускает **Checkpoint Quality Gate** и согласовывает файлы **Status Tracker**.

### 5.2. Модель B: `Multi-Window Autopilot` (Целевая автоматизация)

Автоматизированная оркестрация без ручного ввода команд:
1. Оркестратор подготавливает постоянные **Track Slot** рабочие деревья (`track-<id>`).
2. `AutopilotLauncher` (`src/sdd_parallel/autopilot.py`) формирует команды запуска для целевого харнесса (`antigravity`, `claude-code`, `codex`) с учётом **Routing Override** или базового **EffortTier** (`high` / `medium` / `low`).
3. С флагом `--execute` подсистема `WaveRunner` (`src/sdd_parallel/runner.py`) запускает заданную `TrackExecutionPolicy` параллельно в **Track Slot** каталогах, собирает `.tmp/runner-session.json` и **Run Manifest**, а при `--auto-merge` выполняет барьерное слияние.

### 5.3. Модель C: `In-Session Flat Dispatch` (Устаревший / Только аварийный Fallback)

Запуск субагентов внутри одной сессии чата **DEPRECATED / FALLBACK ONLY**. Режим зарезервирован исключительно для ограниченных сред, где невозможен запуск отдельных окон IDE или внешнего CLI, с учётом отсутствия изоляции **Track Slot** (`CWD`) и исчерпания контекста родительской сессии.

---

## 6. Соответствие домена и реализации (Domain-to-Implementation Mapping)

Каждый канонический термин из [`GLOSSARY.md`](GLOSSARY.md) детерминированно связан с символами кода, артефактами на диске или планируемыми спецификациями Эпохи II:

| # | Канонический термин | Модуль / Символы | Артефакт на диске / Wire / CLI | Статус |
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
| 12 | **Spine Bucket** | `models.py` (`DEFAULT_SPINE_BUCKET_GLOBS`, `extract_spine_bucket`); `scheduler.py` (`build_edges`) | Глобы `**/migrations/**`, `**/versions/**`, `docs/adr/**`; `edges[].conflict_type == "spine_order"` | `Implemented` |
| 13 | **Additive Registry** | `models.py` (`FileRole.ADDITIVE_REGISTRY`); `ast_scanner.py` (`_is_registry_decorator`); `registry_merger.py` (`is_python_registry_candidate`) | `wave-plan.json` (`additive_registries`), `.parallel-lock.json` (`additive_shared_files`) | `Implemented` |
| 14 | **Standard Module** | `models.py` (`FileRole.STANDARD`); `ast_scanner.py` (`classify_file`, `_is_test_path`) | `wave-plan.json` (`exclusive_write_files`) | `Implemented` |
| 15 | **Intra-File Function Isolation** | `models.py` (`shared_function_notes`); `ast_scanner.py` (`are_functions_isolated`, `UNRESOLVED_CALL`); `scheduler.py` (`_has_isolated_function_scope`) | `wave-plan.json` (`function_scope_notes`), `.tmp/track-context.md` | `Implemented` |
| 16 | **Symbol Linking** | `ast_scanner.py` (`get_symbol_definitions`, `resolve_symbols_in_text`, `link_task_symbols`, `link_tasks`); `cli.py` (`_compute_repo_plan`) | Обогащает `write_files` (если пуст) или `impact_files` в `wave-plan.json` | `Implemented` |
| 17 | **Impact Radius** | `models.py` (`TaskNode.impact_files`); `crg_sidecar.py` (`CRGSidecarAdapter.compute_impact_files`); `ast_scanner.py` (`get_importers`) | `.code-review-graph/graph.db` (SQLite WAL), `wave-plan.json` (`impact_files`) | `Implemented` |
| 18 | **Namespace Token** | `models.py` (`TaskNode.namespace_tokens`, `ConflictType.NAMESPACE_COLLISION`); `ast_scanner.py` (`extract_namespace_tokens`) | `wave-plan.json` (`ns:ENV:*`, `ns:CLI:*`, `ns:ROUTE:*`) | `Implemented` |
| 19 | **Type-1 Collision** | `models.py` (`ConflictType.DIRECT_COLLISION`); `scheduler.py` (`build_edges`); `manifest.py` (`extract_prevented_conflicts`) | `wave-plan.json` (`direct_collision`), `.parallel/wave-inspector.html` | `Implemented` |
| 20 | **Type-2 Collision** | `scheduler.py` (`build_edges` A/C/D); `worktree.py` (`compute_track_port` E); `ast_diff_gate.py` (A/B/F/G/H); `benchmark.py` (A–H) | `wave-plan.json`, CLI `plan`, `verify-wave`, `bench --demo`, `demo` | `Implemented` *(предиктивные B/E/F в Epoch II)* |
| 21 | **ConflictEdge** | `models.py` (`ConflictEdge`, `ConflictType`); `scheduler.py` (`build_edges`) | `wave-plan.json` (`edges[]`), `.parallel/wave-<K>-manifest.json` | `Implemented` |
| 22 | **Wave 0** | `models.py` (`WavePlan.wave_zero_blockers`); `SDDAdapterProtocol.check_wave_zero_blockers`; `cli.py` (`plan`, `prepare`) | `wave-plan.json` (`wave_zero_blockers[]`), `execution-plan-parallel.md` | `Implemented` |
| 23 | **WavePlan** | `models.py` (`WavePlan`); `scheduler.py` (`BSPWaveScheduler.schedule`, `reschedule_remaining_waves`); `inspector.py` (`inspect_plan`) | `.parallel/wave-plan.json`, `execution-plan-parallel.md`, `.parallel/wave-inspector.html`; CLI `plan`, `inspect` | `Implemented` |
| 24 | **Wave** | `models.py` (`Wave`); `worktree.py` (`prepare_wave`, `verify_wave`, `merge_wave`); `runner.py` (`WaveRunner.run_wave`) | `wave-plan.json` (`waves[]`), CLI `--wave <K>` | `Implemented` |
| 25 | **WaveTrack** | `models.py` (`WaveTrack`); `scheduler.py` (`schedule`, `reschedule_remaining_waves`) | `wave-plan.json` (`waves[].tracks[]`), CLI `claim-track --track` | `Implemented` |
| 26 | **Track Slot** | `worktree.py` (`WorktreeManager`, `worktree_path_for_track`, `_reset_worktree_slot`, `sync_environment`) | `.worktrees/track-<id>` (по умолчанию) или `~/.gemini/antigravity/worktrees/<Project>/track-<id>` (`--antigravity-layout`); CLI `prepare`, `claim-track` | `Implemented` |
| 27 | **Track Branch** | `worktree.py` (`branch_name_for_track`, `_merge_single_track_branch`); `manifest.py` (`TrackManifestEntry.branch`) | Ветка Git `parallel/track-<id>` (или `parallel/wave-<K>-track-<id>` при `--dynamic-worktrees`) | `Implemented` |
| 28 | **Track Worker** | `autopilot.py` (`AutopilotLauncher`); `runner.py` (`WaveRunner`, `_create_default_invoker`, `SingleShotExecutionPolicy`); `cli.py` (`run-guide`, `autopilot`) | Depth-0 CLI (`agy -p`, `claude -p`, `codex exec`), `<worktree>/.tmp/runner-session.json` | `Implemented` |
| 29 | **Track Context** | `worktree.py` (`render_track_context_md`, `inject_track_boundary`) | `<worktree>/.tmp/track-context.md`, `<worktree>/ACTIVE_TRACK.md` (в `info/exclude`) | `Implemented` |
| 30 | **LockManifest** | `models.py` (`LockManifest`); `worktree.py` (`build_lock_manifest`, `compute_track_port`); `hooks/blast_radius_guard.py` (`find_lock_manifest`) | `<worktree>/.parallel-lock.json` (в `info/exclude`), CLI `check-lock` | `Implemented` |
| 31 | **Scope Guard** | `hooks/blast_radius_guard.py` (`HookDecision`, `evaluate_tool_access`, `_evaluate_command_access`); `worktree.py` (`_apply_os_readonly_locks`); `plugin_installer.py` (`configure_claude_settings`) | `hooks.json` (`PreToolUse`), `.claude/settings.local.json`, ОС `chmod a-w`; CLI `check-lock`, `install-plugin` | `Implemented` |
| 32 | **Scope Escalation** | `hooks/blast_radius_guard.py` (`record_scope_escalation`); `worktree.py` (`check_scope_escalations`, `defer_escalated_task`); `models.py` (`TaskStatus.ESCALATED_DEFERRED`) | `<worktree>/.tmp/scope-escalation.json`, `.parallel/escalations.json`, перепланированный `wave-plan.json` | `Implemented` |
| 33 | **Barrier Checkpoint** | `worktree.py` (`verify_wave`, `merge_wave`, `_apply_adapter_state_on_merge`); `runner.py` (`run_wave(..., auto_merge=True)`) | `.parallel/state.json`, CLI `verify-wave`, `merge`, `autopilot --execute --auto-merge` | `Implemented` |
| 34 | **Pre-Merge AST Diff Gate** | `ast_diff_gate.py` (`run_pre_merge_ast_diff_gate`, `check_virtual_import_cycles`, `check_signature_and_default_drift`, `check_divergent_helper_duplication`, `check_dependency_manifest_collision`) | CLI `verify-wave [--defer-ast-violations]` | `Implemented` |
| 35 | **Checkpoint Quality Gate** | `models.py` (`Wave.checkpoint_gates`); `worktree.py` (`resolve_checkpoint_gates`, `_run_checkpoint_gates`) | `.parallel-config.json` / `pyproject.toml` (`checkpoint_gates`), авто-детект стека; CLI `merge [--skip-gates \| --strict-gates]` | `Implemented` |
| 36 | **Monotonic Status Merger** | `status_merger.py` (`get_status_merger`, `merge_sprint_status_yaml`, `merge_markdown_task_checklists`, `merge_beads_issues_jsonl`, `merge_markdown_ticket_status`) | 3-way слияние **Status Tracker** в `merge`; CLI `merge-status` | `Implemented` |
| 37 | **AST Registry Merger** | `registry_merger.py` (`is_python_registry_candidate`, `merge_python_additive_registry`) | Вызывается в `merge` для Python `ADDITIVE_REGISTRY` (`__init__.py`, `cli.py`, `*/mcp/server.py`) | `Implemented` |
| 38 | **Partial Barrier Merge** | `worktree.py` (`PartialMergeOutcome`, `merge_wave`, `last_merge_outcome`); `runner.py` (`WaveRunSummary.partial_merge_used`) | `.parallel-config.json` (`partial_merge`), CLI `merge [--partial-merge \| --no-partial-merge]` | `Implemented` |
| 39 | **Culprit Isolation** | `worktree.py` (`WorktreeManager._isolate_culprit_tracks_sequentially`) | Вызывается автоматически при падении `checkpoint_gates` в `merge` (`partial_merge=True`) | `Implemented` |
| 40 | **Barrier Feedback** | `models.py` (`BarrierFeedback`); `worktree.py` (`_save_barrier_feedback`, `load_barrier_feedback`, `_record_track_barrier_nack`) | `.parallel/barrier-feedback-<story_id>.json`, `<worktree>/.tmp/barrier-feedback.json`, инжекция в `.tmp/track-context.md` | `Implemented` |
| 41 | **Safety Backup Branch** | `worktree.py` (`_preserve_failed_track_branch`, `WorktreeRollbackManager.rollback_wave`) | Ветки Git `backup/wave-<K>-<track>-failed-<ts>` и `backup/wave-<K>-before-rollback-<ts>` | `Implemented` |
| 42 | **Wave Abort** | `worktree.py` (`WorktreeManager.abort_wave`, `WorktreeRollbackManager.abort_wave`); `cli.py` (`abort-wave`) | Сброс `parallel/track-*` к `HEAD`, очистка `wave-plan.json` и `barrier-feedback-*.json`; CLI `abort-wave` | `Implemented` |
| 43 | **LIFO Wave Rollback** | `worktree.py` (`LIFORollbackViolationError`, `rollback_wave`, `read_parallel_state`); `SDDAdapterProtocol.reset_tasks_status` | `.parallel/state.json`, `backup/wave-<K>-before-rollback-<ts>`; CLI `rollback-wave` | `Implemented` |
| 44 | **EffortTier** | `models.py` (`EffortTier`); `autopilot.py` (`_MODEL_MAP`, `resolve_model_for_effort`) | `wave-plan.json` (`effort`), `--effort` / `CLAUDE_CODE_SUBAGENT_EFFORT` | `Implemented` |
| 45 | **TaskStructuralSignals** | `models.py` (`TaskStructuralSignals`); `scheduler.py` (`compute_structural_signals`); `worktree.py` (`_track_merge_priority`) | `wave-plan.json` (`tasks[].structural_signals`) | `Implemented` |
| 46 | **Routing Override** | `models.py` (`RoutingOverride`); `manifest.py` (`load_routing_overrides`, `apply_routing_overrides`); `cli.py` (`--routing-file`) | Внешний JSON `routing-overrides.json`; CLI `--routing-file` в `plan`, `prepare`, `run-guide`, `autopilot` | `Implemented` |
| 47 | **TaskIntentVector** | *Планируется:* контракт `TaskIntentVector` | *Планируется:* `wave-plan.json` (`intent_vector`), CLI `--intent-file`, `--extractor` | `Planned (Epoch II)` |
| 48 | **Intent Collision Classifier** | *Планируется:* `IntentCollisionClassifier`, `ConflictType.INTENT_COLLISION` | *Планируется:* `predictions.json`, рёбра `intent_collision` в `wave-plan.json` | `Planned (Epoch II)` |
| 49 | **Bounded Cyclic Review** | `runner.py` (`BoundedCyclicReviewPolicy`, `IterationDirective`, `ReviewVerdict`) | `.tmp/exhaustion-triage.json`, CLI `autopilot --policy cyclic-review --max-iterations` *(CLI-подключение ревьюера планируется)* | `Implemented (Core) / Planned (CLI Wiring)` |
| 50 | **Run Manifest** | `manifest.py` (`WaveRunManifest`, `TrackManifestEntry`, `harvest_wave_manifest`, `save_wave_manifest`) | `.parallel/wave-<K>-manifest.json`, `.parallel/run-manifest.json`; пишется в `verify-wave`, `merge`, `autopilot --execute` | `Implemented` |
