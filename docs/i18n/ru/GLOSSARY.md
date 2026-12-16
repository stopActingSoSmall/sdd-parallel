# 📖 SDD-Parallel — Доменный глоссарий (Ubiquitous Language)

<p align="center">
  <b>🌐 Язык:</b>
  <a href="../../../GLOSSARY.md">English</a> |
  <a href="../zh-CN/GLOSSARY.md">简体中文</a> |
  <a href="../es/GLOSSARY.md">Español</a> |
  <a href="../pt-BR/GLOSSARY.md">Português (BR)</a> |
  <a href="../ja/GLOSSARY.md">日本語</a> |
  <a href="../ko/GLOSSARY.md">한국어</a> |
  <b>Русский</b>
</p>

Детерминированный планировщик параллельных волн, провайдер изолированных рабочих слотов и барьерный мердж-шлюз для разработки на основе спецификаций (SDD). Ядро `sdd-parallel` (далее *ядро*) работает без вызовов языковых моделей и переводит внешние артефакты спецификаций в бесконфликтное параллельное расписание с защитой от семантических коллизий 2-го рода.

---

## Словарь домена (Language)

### 1. Единицы работы и артефакты SDD

| Термин | Слой | Роль | Изменяемость во время Wave |
| :--- | :--- | :--- | :--- |
| **SDD Kit** | Внешняя методология | Владеет форматом роадмапа, спек и статусов | Только чтение через **Kit Adapter** |
| **Kit Adapter** | Мост интеграции | Переводит **SDD Kit** ↔ **TaskNode** / **TaskStatus** | Синхронизируется на **Barrier Checkpoint** или **LIFO Wave Rollback** |
| **Epic** | Логическая группа | Задаёт область ID **TaskNode** и общие контракты | Только чтение |
| **TaskNode** | Каноническая единица работы | Планируется по **Wave** | **TaskStatus** растёт; **Write Surface** расширяется только через **Scope Escalation** |
| **TaskStatus** | Состояние цикла | Отслеживает прогресс **TaskNode** | Движется вперёд; сброс только при эскалации, отклонении или откате |
| **Write Surface** | Множество файлов | Файлы для создания или правки в **TaskNode** | Ограничено **LockManifest**; расширяется только через **Scope Escalation** |
| **Read Surface** | Множество файлов | Файлы только для чтения или импорта в **TaskNode** | Только чтение |
| **Status Tracker** | Разделяемый артефакт **SDD Kit** | Фиксирует текущий **TaskStatus** каждого **TaskNode** | Обновляется **во время Wave** **Track Worker** (сводится **Monotonic Status Merger**) или **Kit Adapter** |
| **Protected Contract** | Разделяемый артефакт **SDD Kit** | Общий контракт проектирования, архитектуры или конфига | **Только чтение** **во время Wave**; правится на главной ветке в **Wave 0** или между **Wave** |

**SDD Kit**:
Внешняя методология спецификаций, управляющая дорожной картой, контрактами проектирования и артефактами задач в репозитории в собственном формате.
Rule: При наличии нескольких **SDD Kit** в одном репозитории ядро активирует один целевой **SDD Kit** с незавершёнными **TaskNode** и выдаёт диагностику о сосуществовании остальных.
_Avoid_: backlog tool, tracker plugin, project manager
Code: `ADAPTER_REGISTRY`, `detect_sdd_kits`, `get_adapter`

**Kit Adapter**:
Двусторонний мост для конкретного **SDD Kit**, извлекающий канонические **TaskNode** перед планированием и синхронизирующий обновлённый **TaskStatus** обратно в **Status Tracker** на **Barrier Checkpoint** или при **LIFO Wave Rollback**.
_Avoid_: parser, connector, loader
Code: `SDDAdapterProtocol`

**Epic**:
Именованная группа связанных **TaskNode** внутри **SDD Kit** (инициатива, фича или фаза), задающая область видимости их идентификаторов и способная требовать общий **Protected Contract** до запуска **Wave**.
_Avoid_: feature folder, milestone
Code: `TaskNode.epic_id`, `BMADAdapter.check_epic_contexts`

**TaskNode**:
Единственная каноническая единица работы внутри ядра, извлечённая из **SDD Kit** и определяемая своим **TaskStatus**, **Write Surface**, **Read Surface** и явными зависимостями от других **TaskNode**.
_Avoid_: story, ticket, issue, work item (использовать эти слова только при цитировании сырых артефактов внешнего **SDD Kit**)
Code: `TaskNode`

**TaskStatus**:
Состояние жизненного цикла **TaskNode**, прогресс которого при штатном исполнении движется строго вперёд к завершению.
Rule: При сведении через **Monotonic Status Merger** **TaskStatus** продвигается только вперёд; сброс назад происходит исключительно при **Scope Escalation**, отклонении в **Partial Barrier Merge** или **LIFO Wave Rollback**.
_Avoid_: state, stage, triage label
Code: `TaskStatus`, `TaskStatus.rank`, `TaskStatus.from_raw`

**Write Surface**:
Множество файлов репозитория, подлежащих созданию или модификации при исполнении **TaskNode**.
_Avoid_: target files, touched files
Code: `TaskNode.write_files`, `WaveTrack.exclusive_write_files` (wire: `"write_files"`)

**Read Surface**:
Множество файлов репозитория, доступных **TaskNode** в режиме **только чтение** (для чтения или импорта).
_Avoid_: context files
Code: `TaskNode.read_files` (wire: `"read_files"`)

**Status Tracker**:
Разделяемый артефакт внешнего **SDD Kit**, фиксирующий текущий **TaskStatus** каждого **TaskNode**.
Rule: Обновляется **во время Wave** параллельными процессами **Track Worker** (сводится **на Barrier Checkpoint (при слиянии)** через **Monotonic Status Merger**) и синхронизируется **на Barrier Checkpoint (после слияния)** или при **LIFO Wave Rollback** через **Kit Adapter**.
_Avoid_: status file, progress log, backlog file
Code: `SDDAdapterProtocol.get_status_files`, `SDDAdapterProtocol.reset_tasks_status`

**Protected Contract**:
Разделяемый артефакт внешнего **SDD Kit**, содержащий общие контракты проектирования, архитектуры или конфигурации.
Rule: Блокируется (**только чтение**) для каждого **Track Worker** **во время Wave**; обновляется только на главной ветке вне параллельного исполнения (в **Wave 0** или между **Wave**).
_Avoid_: locked spec, static doc
Code: `SDDAdapterProtocol.get_forbidden_files`, `LockManifest.forbidden_files` (wire: `"forbidden_files"`)

### 2. Таксономия файлов и граф конфликтов

#### Роли файлов и бакеты

| Термин | Объект | Запись в одной Wave? | Условие / исключение | ConflictEdge |
| :--- | :--- | :--- | :--- | :--- |
| **Spine File** | Модуль ядра (схема, контракты, высокосвязное ядро) | Нет → **в разных Wave в заданном порядке** | Исключений нет | **направленное ConflictEdge** |
| **Spine Bucket** | Каталог последовательно нумеруемых артефактов | Нет → **в разных Wave в заданном порядке** | Действует даже при разных именах файлов | **направленное ConflictEdge** |
| **Standard Module** | Обычный модуль (бизнес-логика, UI, тесты) | Нет → **в разных Wave** | Кроме **Intra-File Function Isolation** | **ненаправленное ConflictEdge** (**Type-1 Collision**) |
| **Additive Registry** | Модуль-точка входа (экспорты, регистрации) | Да → **в одной Wave** | Только независимые добавления для **AST Registry Merger** | Нет |

#### Типы коллизий и сигналы обнаружения

| Термин | Категория | Текстовые маркеры? | Триггер / роль | Ребро / эффект |
| :--- | :--- | :--- | :--- | :--- |
| **Type-1 Collision** | Класс конфликта | Да (маркеры Git) | Общий **Standard Module** в **Write Surface** без **Intra-File Function Isolation** | **ненаправленное ConflictEdge** |
| **Type-2 Collision** | Класс конфликта | Нет (сливается чисто, ломает семантику) | Семантическое пересечение по классам A–H (**Impact Radius**, **Spine Bucket**, **Namespace Token**, **TaskIntentVector**) | **ConflictEdge** или блок на **Pre-Merge AST Diff Gate** |
| **Impact Radius** | Множество модулей | — | Зависимые модули в графе вызовов/импортов вокруг **Write Surface** | Пересечение с чужой **Write Surface** даёт **Type-2 Collision** |
| **Namespace Token** | Идентификатор интерфейса | — | Общий CLI-флаг, переменная окружения или HTTP-маршрут | Совпадение даёт **Type-2 Collision** (**ненаправленное ConflictEdge**) |
| **Symbol Linking** | Статический резолвер | — | Сопоставляет имена классов, функций и отфильтрованных констант из спеки с путями файлов | Добавляет пути только в **Impact Radius**; выдаёт рекомендации при пустой **Write Surface** |

**FileRole**:
Архитектурная классификация файла репозитория — **Spine File**, **Additive Registry** или **Standard Module**, — определяющая допустимость его включения в **Write Surface** нескольких **TaskNode** **в одной Wave**.
_Avoid_: file type, module category
Code: `FileRole`, `ASTHotspotScanner.classify_file`, `BSPWaveScheduler.get_file_role`

**Spine File**:
Фундаментальный модуль ядра системы (схема данных, контракты или высокосвязное ядро), параллельная правка которого создаёт риск поломки зависимых модулей.
Rule: **TaskNode** с общим **Spine File** в **Write Surface** всегда идут **в разных Wave в заданном порядке** через **направленное ConflictEdge**, без исключений изоляции.
_Avoid_: core file, shared file, bottleneck
Code: `FileRole.SPINE`, `DEFAULT_CONTRACT_GLOBS`, `is_contract_file`

**Spine Bucket**:
Каталог последовательно нумеруемых артефактов (например, миграций схемы или записей архитектурных решений), группируемый на уровне каталога, а не имени файла.
Rule: **TaskNode**, затрагивающие файлы одного **Spine Bucket** в **Write Surface**, всегда идут **в разных Wave в заданном порядке** через **направленное ConflictEdge** (по явным зависимостям, истории волн или порядку в списке задач), даже при несовпадающих именах файлов.
_Avoid_: migration folder, locked directory
Code: `DEFAULT_SPINE_BUCKET_GLOBS`, `extract_spine_bucket`

**Additive Registry**:
Модуль-точка входа, предназначенный для независимых регистраций, импортов или экспортов символов вместо правки общей логики.
Rule: **TaskNode** с общим **Additive Registry** в **Write Surface** допускаются **в одной Wave** без **ConflictEdge**, если вносят только независимые добавления, сводимые через **AST Registry Merger**.
_Avoid_: shared router, union file
Code: `FileRole.ADDITIVE_REGISTRY`, `is_python_registry_candidate`

**Standard Module**:
Обычный модуль бизнес-логики, представления или тестов за пределами ролей **Spine File** и **Additive Registry**.
Rule: **TaskNode** с общим **Standard Module** в **Write Surface** идут **в разных Wave** через **ненаправленное ConflictEdge**, если не выполняется **Intra-File Function Isolation**.
_Avoid_: regular file, leaf file
Code: `FileRole.STANDARD`

**Intra-File Function Isolation**:
Условие, при котором изменения в **Write Surface** двух **TaskNode** затрагивают разные существующие функции внутри одного **Standard Module** без прямых или транзитивных связей вызова между ними внутри файла.
Rule: Изоляция требует подключённого AST-сканера, статически проверяющего граф вызовов модуля; без AST-сканера планировщик действует по принципу fail-closed и ставит задачи **в разных Wave**.
_Avoid_: line-level scope, function lock
Code: `ASTHotspotScanner.are_functions_isolated`, `BSPWaveScheduler._has_isolated_function_scope`

**Symbol Linking**:
Статическое разрешение имён классов, функций/методов и отфильтрованных констант в верхнем регистре, упомянутых в спецификации **TaskNode**, в пути к файлам репозитория с отсечением неоднозначных символов.
Rule: Работая строго в режиме Impact-Only, добавляет найденные файлы только в **Impact Radius**, никогда не изменяет **Write Surface** и формирует рекомендательные подсказки путей вне **Spine File** при пустой **Write Surface** (контролируется по каждой **Wave** до подготовки **Track Slot**).
_Avoid_: fuzzy matching, text search
Code: `ASTHotspotScanner.link_tasks`, `ASTHotspotScanner.resolve_symbols_in_text`, `TaskNode.suggested_write_files`

**Impact Radius**:
Множество модулей репозитория в окрестности графа вызовов и импортов вокруг **Write Surface** конкретного **TaskNode**, которые могут быть семантически затронуты его изменениями.
Rule: Пересечение **Write Surface** одного **TaskNode** с **Impact Radius** другого **TaskNode** (вне **Additive Registry**) порождает **Type-2 Collision** и ставит задачи **в разных Wave** через **ненаправленное ConflictEdge**.
_Avoid_: blast radius, dependency tree
Code: `TaskNode.impact_files`, `CRGSidecarAdapter.compute_impact_files`, `ASTHotspotScanner.get_importers`

**Namespace Token**:
Глобальный идентификатор внешнего интерфейса системы — флаг командной строки, переменная окружения или HTTP-маршрут, — заявленный в спецификации **TaskNode**.
Rule: Совпадение **Namespace Token** у двух **TaskNode** порождает **Type-2 Collision** и ставит их **в разных Wave** через **ненаправленное ConflictEdge**, даже при непересекающихся **Write Surface**.
_Avoid_: global key, symbol name
Code: `TaskNode.namespace_tokens`, `ASTHotspotScanner.extract_namespace_tokens`, `ConflictType.NAMESPACE_COLLISION`

**Type-1 Collision**:
Текстовый конфликт слияния, при котором параллельные правки двух **TaskNode** дают пересекающиеся участки диффа и текстовые маркеры конфликта Git.
Rule: Возникает при общем **Standard Module** в **Write Surface** двух **TaskNode** без **Intra-File Function Isolation** и ставит их **в разных Wave** через **ненаправленное ConflictEdge**.
_Avoid_: git conflict, file overlap
Code: `ConflictType.DIRECT_COLLISION`, `BSPWaveScheduler.build_edges`

**Type-2 Collision**:
Семантический конфликт второго рода — также именуемый *семантической мердж-бомбой (Semantic Merge-Bomb)*, — при котором параллельные **Track Branch** сливаются чисто без текстовых маркеров конфликта, но нарушают компиляцию, типизацию, инварианты или архитектуру в рамках восьми взаимоисключающих классов (A–H, см. `ARCHITECTURE.md`).
Rule: Предварительные сигналы (**Spine Bucket**, **Impact Radius**, **Namespace Token**, **TaskIntentVector**) ставят задачи **в разных Wave** через **ConflictEdge**, а структурные коллизии перехватываются **на Barrier Checkpoint (до слияния)** через **Pre-Merge AST Diff Gate**.
_Avoid_: silent bug, logical conflict
Code: `ConflictType.SEMANTIC_COLLISION`, `ConflictType.SPINE_ORDER`, `ConflictType.NAMESPACE_COLLISION`

**ConflictEdge**:
Ограничивающее ребро между двумя **TaskNode** в графе конфликтов ядра, ставящее их **в разных Wave**.
Rule: Бывает *направленное* **ConflictEdge** (при явной зависимости, общем **Spine File** или **Spine Bucket** — задачи идут **в разных Wave в заданном порядке**) либо *ненаправленное* **ConflictEdge** (при **Type-1 Collision** или **Type-2 Collision**).
_Avoid_: dependency link, blocker
Code: `ConflictEdge`, `ConflictType`, `BSPWaveScheduler.build_edges`

### 3. Планирование волн и изоляция слотов

| Термин | Слой (Вопрос) | Время жизни | Роль в Wave |
| :--- | :--- | :--- | :--- |
| **WaveTrack** | Логическое назначение (*что делать*) | Одна **Wave** | Назначает последовательные **TaskNode** в один **Track Slot** |
| **Track Slot** | Физическая директория (*где на диске*) | Постоянная между **Wave** | Переиспользуемая рабочая копия с общими тяжёлыми зависимостями |
| **Track Branch** | Ветка контроля версий (*куда коммитить*) | Одна **Wave** | Изолированная ветка, сливаемая в главную на **Barrier Checkpoint** |
| **Track Worker** | Агент-исполнитель (*кто выполняет*) | Одна **Wave** | Процесс верхнего уровня, выполняющий **WaveTrack** в **Track Slot** |
| **Track Context** | Операционный брифинг (*что ему сказано*) | Одна **Wave** | Передаёт **WaveTrack**, **Write Surface**, блокировки и **Barrier Feedback** |
| **LockManifest** | Периметр безопасности (*что разрешено*) | Одна **Wave** | Машиночитаемые правила доступа под контролем **Scope Guard** |
| **Scope Guard** | Механизм контроля (*кто блокирует*) | Исполнение **Wave** | Перехватывает операции агента для соблюдения **LockManifest** |
| **Scope Escalation** | Протокол расширения (*как расширить*) | В **Wave**, решается на барьере | Переносит задачу с расширением **Write Surface** в следующую **Wave** |

**Wave 0**:
Предстартовая подготовительная фаза на главной ветке репозитория до запуска первой параллельной **Wave**, в рамках которой устраняются незафиксированные изменения, финализируются обязательные **Protected Contract** и выносятся общие базовые утилиты.
_Avoid_: pre-flight step, setup phase
Code: `WavePlan.wave_zero_blockers`, `SDDAdapterProtocol.check_wave_zero_blockers`

**WavePlan**:
Полный детерминированный план исполнения, построенный по ацикличному графу **ConflictEdge** и распределяющий 100% незавершённых **TaskNode** активного **SDD Kit** по упорядоченным **Wave**.
_Avoid_: roadmap, schedule file
Code: `WavePlan`, `BSPWaveScheduler.schedule`, `BSPWaveScheduler.reschedule_remaining_waves`

**Wave**:
Один шаг синхронного параллельного исполнения (Bulk Synchronous Parallel), объединяющий множество взаимно бесконфликтных **WaveTrack**, которые выполняются одновременно вплоть до общего **Barrier Checkpoint**.
_Avoid_: batch, sprint, phase, stage
Code: `Wave`, `WorktreeManager.prepare_wave`, `WorktreeManager.merge_wave`

**WaveTrack**:
Логическое назначение на одну **Wave** одного или нескольких последовательных **TaskNode** в конкретный **Track Slot**.
_Avoid_: slot, worktree, thread, lane
Code: `WaveTrack`

**Track Slot**:
Постоянная физическая директория рабочей копии на диске, разделяющая тяжёлые зависимости окружения с главным репозиторием и переиспользуемая между **Wave** через сброс на месте без удаления каталога.
_Avoid_: ephemeral worktree, track, container
Code: `WorktreeManager.worktree_path_for_track`, `WorktreeManager.sync_environment`

**Track Branch**:
Изолированная ветка системы контроля версий на одну **Wave**, привязанная к **Track Slot** и интегрируемая в главную ветку на **Barrier Checkpoint**.
_Avoid_: feature branch, task branch
Code: `WorktreeManager.branch_name_for_track`, `TrackManifestEntry.branch`

**Track Worker**:
Изолированный агентный процесс верхнего уровня на одну **Wave**, запущенный непосредственно в **Track Slot** для выполнения назначенного **WaveTrack** под управлением **Track Context** и **LockManifest**.
_Avoid_: subagent, background thread, worker agent
Code: `AutopilotLauncher`, `WaveRunner`, `SingleShotExecutionPolicy`

**Track Context**:
Операционный брифинг на одну **Wave** внутри **Track Slot**, сообщающий **Track Worker** назначенный **WaveTrack**, допустимую **Write Surface**, заблокированные соседние файлы и накопленный **Barrier Feedback**.
_Avoid_: worker prompt, context dump
Code: `WorktreeManager.render_track_context_md`, `WorktreeManager.inject_track_boundary`

**LockManifest**:
Машиночитаемый периметр безопасности на одну **Wave** внутри **Track Slot**, задающий разрешённые шаблоны записи, разделяемые **Additive Registry**, запрещённые файлы соседей или **Protected Contract** и изолированные ресурсы среды.
_Avoid_: permission file, acl config, blast radius
Code: `LockManifest`, `WorktreeManager.build_lock_manifest`, `find_lock_manifest`

**Scope Guard**:
Механизм принудительной изоляции внутри **Track Slot**, перехватывающий файловые и командные операции **Track Worker** и выставляющий блокировки файловой системы для запрета записи за пределами **LockManifest**.
_Avoid_: sandbox, linter, firewall
Code: `HookDecision`, `evaluate_tool_access`, `configure_claude_settings`

**Scope Escalation**:
Штатный протокол динамического расширения границ задачи во время **Wave** при обращении **Track Worker** к файлу, запрещённому в **LockManifest**.
Rule: **Во время Wave** **Track Worker** останавливает правку и фиксирует запрос расширения; **на Barrier Checkpoint (до слияния)** ядро добавляет файл в **Write Surface** этого **TaskNode** и переносит его в последующую **Wave**.
_Avoid_: lock violation, barrier NACK, permission error
Code: `record_scope_escalation`, `WorktreeManager.check_scope_escalations`, `TaskStatus.ESCALATED_DEFERRED`

### 4. Барьерное слияние и самовосстановление

| Термин | Фаза | Триггер | Эффект для главной ветки |
| :--- | :--- | :--- | :--- |
| **Pre-Merge AST Diff Gate** | **на Barrier Checkpoint (до слияния)** | Каждый **Barrier Checkpoint** | Блокирует слияние конфликтующих диффов **Track Branch** |
| **Monotonic Status Merger** | **на Barrier Checkpoint (при слиянии)** | Правки общего **Status Tracker** | Продвигает **TaskStatus** строго вперёд без конфликтов |
| **AST Registry Merger** | **на Barrier Checkpoint (при слиянии)** | Правки общего **Additive Registry** | Сводит независимые добавления; при коллизии отказ в **Partial Barrier Merge** |
| **Checkpoint Quality Gate** | **на Barrier Checkpoint (после слияния)** | Интегрированная главная ветка | Подтверждает здоровье ветки или запускает **Culprit Isolation** |
| **Partial Barrier Merge** | **на Barrier Checkpoint (при слиянии)** | Сбой любого трека на аудите/шлюзе | Фиксирует здоровые **Track Branch**; изолирует сбойный **WaveTrack** |
| **Culprit Isolation** | **на Barrier Checkpoint (при слиянии)** | Сбой общего **Checkpoint Quality Gate** | Последовательно перенакатывает кандидатов для поиска виновника |
| **Safety Backup Branch** | **на Barrier Checkpoint** (до/при/после слияния) / откат | До отклонения трека или **LIFO Wave Rollback** | Сохраняет коммиты **Track Worker** вне главной ветки |
| **Barrier Feedback** | **на Barrier Checkpoint** (до/при/после слияния) | Перенос сбойного **WaveTrack** | Передаёт диагностику сбоя в **Track Context** следующей **Wave** |
| **Wave Abort** | **до Barrier Checkpoint** (не слита) | Отмена активной **Wave** | Сбрасывает **Track Slot**, не трогая главную ветку |
| **LIFO Wave Rollback** | **после слияния Wave** (слита) | Баг после слияния последней **Wave** | Откатывает главную ветку к добарьерному коммиту в порядке LIFO |

**Barrier Checkpoint**:
Точка синхронизации в конце **Wave**, где каждая **Track Branch** проходит аудит **LockManifest**, анализ **Pre-Merge AST Diff Gate** и проверку **Checkpoint Quality Gate** перед переходом к следующей **Wave**.
_Avoid_: sync point, release gate, merge step
Code: `WorktreeManager.verify_wave`, `WorktreeManager.merge_wave`

**Pre-Merge AST Diff Gate**:
Проверочный шлюз на **Barrier Checkpoint**, статически анализирующий диффы параллельных **Track Branch** **на Barrier Checkpoint (до слияния)** для перехвата структурных **Type-2 Collision**.
_Avoid_: linter, pre-commit hook
Code: `run_pre_merge_ast_diff_gate`, `ASTGateFinding`

**Checkpoint Quality Gate**:
Проверочный шлюз на **Barrier Checkpoint**, запускающий стек-независимые проверки проекта (автотесты, проверку типов, линтер) **на Barrier Checkpoint (после слияния)** для подтверждения работоспособности интегрированной главной ветки.
_Avoid_: ci script, smoke test
Code: `Wave.checkpoint_gates`, `resolve_checkpoint_gates`

**Monotonic Status Merger**:
Детерминированный трёхсторонний мерджер для артефактов **Status Tracker**, выбирающий максимальный ранг **TaskStatus** между базой и сливаемыми ветками.
Rule: Выполняется **на Barrier Checkpoint (при слиянии)** и гарантирует бесконфликтное сведение статусов за счёт строго монотонного продвижения **TaskStatus** вперёд.
_Avoid_: yaml resolver, git union merge
Code: `get_status_merger`, `merge_sprint_status_yaml`, `merge_markdown_task_checklists`

**AST Registry Merger**:
Детерминированный трёхсторонний синтаксический мерджер для файлов **Additive Registry**, объединяющий непересекающиеся импорты, экспорты и новые верхнеуровневые определения.
Rule: Выполняется **на Barrier Checkpoint (при слиянии)** и завершается отказом (fail-closed) в **Partial Barrier Merge** при мутации существующих определений или коллизии символов.
_Avoid_: text merger, regex merger
Code: `merge_python_additive_registry`, `is_python_registry_candidate`

**Partial Barrier Merge**:
Режим барьерной интеграции, выполняемый **на Barrier Checkpoint (при слиянии)**, при котором здоровые коммиты **Track Branch** инкрементально фиксируются в главной ветке, а сбойные **WaveTrack** изолируются и **переносятся в последующую Wave** без потери работы здоровых соседей.
_Avoid_: best-effort merge, cherry-pick
Code: `PartialMergeOutcome`, `WorktreeManager.merge_wave`

**Culprit Isolation**:
Детерминированная процедура локализации виновника, выполняемая **на Barrier Checkpoint (при слиянии)**, которая выявляет **WaveTrack**, сломавший объединённый **Checkpoint Quality Gate**, путём последовательного повторного слияния кандидатных **Track Branch** поверх уже принятого здорового префикса.
_Avoid_: culprit bisection, git bisect, random retry
Code: `WorktreeManager._isolate_culprit_tracks_sequentially`

**Barrier Feedback**:
Структурированный диагностический пакет, формируемый ядром при отказе **WaveTrack** на **Barrier Checkpoint** и содержащий стадию сбоя, диагностический вывод и ссылку на **Safety Backup Branch** для передачи в **Track Context** следующей **Wave**.
_Avoid_: barrier NACK, error log, scope escalation, crash report
Code: `BarrierFeedback`, `load_barrier_feedback`

**Safety Backup Branch**:
Сохранённая страховочная ветка системы контроля версий, не перезаписываемая ядром и автоматически создаваемая перед отклонением сбойного **WaveTrack** или перед выполнением **LIFO Wave Rollback**, чтобы код **Track Worker** не был утрачен.
_Avoid_: temp branch, stash, backup ref
Code: `WorktreeManager._preserve_failed_track_branch`, `WorktreeRollbackManager.rollback_wave`

**Wave Abort**:
Добарьерная операция отмены активной *ещё не слитой* **Wave**, выполняемая **до Barrier Checkpoint**.
Rule: Сбрасывает все рабочие копии **Track Slot** к текущему состоянию главной ветки без изменения самой главной ветки, истории **Safety Backup Branch** и ранее завершённых **Wave**.
_Avoid_: wave rollback, git reset
Code: `WorktreeManager.abort_wave`, `WorktreeRollbackManager.abort_wave`

**LIFO Wave Rollback**:
Постбарьерная операция транзакционного отката последней *уже слитой* **Wave**, выполняемая **после слияния Wave** строго в порядке «последняя вошла — первой вышла» (Last-In-First-Out).
Rule: Сохраняет **Safety Backup Branch**, возвращает главную ветку к добарьерному коммиту и сбрасывает **TaskStatus** через **Kit Adapter**.
_Avoid_: git revert, wave abort
Code: `LIFORollbackViolationError`, `WorktreeRollbackManager.rollback_wave`

### 5. Политики исполнения и внешние контракты

| Термин | Контракт / роль | Статус | Назначение |
| :--- | :--- | :--- | :--- |
| **EffortTier** | Базовая подсказка | Реализован | Грубый уровень сложности при отсутствии **Routing Override** |
| **TaskStructuralSignals** | Исходящий контракт | Реализован | Статические метрики сложности **TaskNode** в **WavePlan** |
| **Routing Override** | Входящий контракт | Реализован | Модель, глубина рассуждений и режим поверх **EffortTier** |
| **TaskIntentVector** | Докодовый паспорт | *(Планируемый)* | Предлагаемые утилиты, инварианты, **Namespace Token**, ресурсы |
| **Intent Collision Classifier** | Опциональный классификатор | *(Планируемый)* | Добавляет упреждающее **ConflictEdge** против скрытых **Type-2 Collision** |
| **Bounded Cyclic Review** | Политика исполнения | Реализован | Цикл воркер–ревьюер с бюджетом итераций и гашением осцилляций |
| **Run Manifest** | Исходящий реестр аудита | Реализован | Коммиты, изменённые файлы, предотвращённые **ConflictEdge**, ID сессий |

**EffortTier**:
Грубая базовая подсказка уровня когнитивной сложности (низкий, средний или высокий), назначаемая **TaskNode** по умолчанию при отсутствии внешнего **Routing Override**.
_Avoid_: model tier, cost tier
Code: `EffortTier`, `AutopilotLauncher.resolve_model_for_effort`

**TaskStructuralSignals**:
Детерминированный вектор статических метрик сложности каждого **TaskNode**, вычисляемый ядром и экспортируемый в **WavePlan** для внешних систем маршрутизации.
_Avoid_: token estimate, cost score
Code: `TaskStructuralSignals`, `BSPWaveScheduler.compute_structural_signals`

**Routing Override**:
Внешний входной контракт, передающий для каждого **TaskNode** выбор модели, уровень рассуждений и режим исполнения поверх **EffortTier** при запуске **Track Worker**.
_Avoid_: internal router config, model map
Code: `RoutingOverride`, `load_routing_overrides`, `apply_routing_overrides`

**TaskIntentVector**:
*(Планируемый контракт)* Структурированный паспорт семантических намерений, извлекаемый из спецификации **TaskNode** до написания кода и фиксирующий предлагаемые новые утилиты, изменяемые поведенческие инварианты, заявляемые **Namespace Token** и разделяемые ресурсы среды.
_Avoid_: embedding, prompt summary
Code: —

**Intent Collision Classifier**:
*(Планируемый контракт)* Опциональный попарный классификатор, сопоставляющий паспорта **TaskIntentVector** несвязанных по файлам **TaskNode** при построении **WavePlan** и ставящий их **в разных Wave** через упреждающее **ConflictEdge** против скрытых **Type-2 Collision**.
_Avoid_: llm planner, duplicate checker
Code: —

**Bounded Cyclic Review**:
Политика автономного исполнения **WaveTrack**, в которой **Track Worker** и независимый ревьюер работают в ограниченном бюджете итераций с заморозкой кода при квалифицированном вердикте и гашением циклических осцилляций правок.
_Avoid_: infinite agent loop, parent polling
Code: `BoundedCyclicReviewPolicy`, `IterationDirective`, `ReviewVerdict`

**Run Manifest**:
Структурированный реестр фактов исполнения, записываемый **на Barrier Checkpoint (до слияния)** строго до сброса **Track Slot** и фиксирующий хэши коммитов, изменённые файлы, предотвращённые **ConflictEdge** и идентификаторы сессий **Track Worker** для аудита и внешней наблюдаемости.
_Avoid_: telemetry log, trace dump
Code: `WaveRunManifest`, `harvest_wave_manifest`, `save_wave_manifest`

---

## Связи сущностей (Relationships)

- В одном репозитории могут сосуществовать артефакты нескольких **SDD Kit**; ядро активирует один **SDD Kit** и выдаёт диагностику о сосуществовании остальных.
- Каждый **SDD Kit** обслуживается ровно одним **Kit Adapter**, который переводит его артефакты в **TaskNode** (сгруппированные по **Epic**), определяет его **Status Tracker** и защищает его **Protected Contract**.
- Каждый **TaskNode** обладает **TaskStatus**, **Write Surface**, **Read Surface** и **TaskStructuralSignals**; **Symbol Linking** дополняет только его **Impact Radius** (не изменяя **Write Surface**) и выдаёт рекомендации при пустой **Write Surface**, контролируемой по каждой **Wave** до подготовки **Track Slot**.
- Каждый файл репозитория получает **FileRole** (**Spine File**, **Additive Registry** или **Standard Module**), а каталоги последовательных артефактов объединяются в **Spine Bucket**.
- **TaskNode** с общим **Spine File** или **Spine Bucket** в **Write Surface** идут **в разных Wave в заданном порядке** через **направленное ConflictEdge**; **TaskNode** с общим **Standard Module** идут **в разных Wave** через **ненаправленное ConflictEdge** (**Type-1 Collision**), если не выполняется **Intra-File Function Isolation**; **TaskNode** с общим **Additive Registry** могут идти **в одной Wave**.
- Семантические пересечения по **Impact Radius**, **Namespace Token** или **TaskIntentVector** порождают **Type-2 Collision** и ставят задачи **в разных Wave** через **ненаправленное ConflictEdge** (включая предсказания **Intent Collision Classifier**).
- **WavePlan** распределяет 100% незавершённых **TaskNode** по упорядоченным **Wave**, которым предшествует **Wave 0**.
- Каждая **Wave** состоит из взаимно бесконфликтных **WaveTrack**; каждый **WaveTrack** закрепляется за одним постоянным **Track Slot**, одной **Track Branch**, одним **Track Worker**, одним **Track Context** и одним **LockManifest** под контролем **Scope Guard**.
- **Scope Escalation**, зафиксированный **во время Wave**, обрабатывается **на Barrier Checkpoint (до слияния)**: расширяет **Write Surface** затронутого **TaskNode** и переносит его в последующую **Wave**; сбой на **Barrier Checkpoint** изолирует виновника через **Partial Barrier Merge** и **Culprit Isolation**, сохраняет его код в **Safety Backup Branch** и передаёт **Barrier Feedback** в **Track Context** следующей **Wave**.
- Каждая **Wave** завершается на **Barrier Checkpoint**, проходя **Pre-Merge AST Diff Gate** и запись **Run Manifest** (до слияния), **Monotonic Status Merger** и **AST Registry Merger** (при слиянии), а также **Checkpoint Quality Gate** (после слияния) до сброса **Track Slot**.
- **До Barrier Checkpoint** активная *не слитая* **Wave** отменяется через **Wave Abort**; **после слияния Wave** последняя *слитая* **Wave** откатывается через **LIFO Wave Rollback**.
- **TaskStructuralSignals** экспортируются наружу внешним системам маршрутизации, **Routing Override** поступает внутрь поверх **EffortTier** при запуске **Track Worker**, а **Run Manifest** экспортируется наружу для аудита и систем наблюдаемости.

---

## Примеры диалогов (Example dialogue)

### 1. Многокитовость, контракты и связывание символов

> **Разработчик:** «В репозитории остались старые артефакты одного **SDD Kit**, а актуальные задачи ведутся в другом **SDD Kit**. К тому же в описаниях новых **TaskNode** вообще нет путей к файлам — только названия классов».
> **Эксперт домена:** «Ядро обнаружит оба **SDD Kit**, активирует только тот, где есть незавершённые **TaskNode**, и выдаст диагностику о сосуществовании. Его **Kit Adapter** загрузит задачи, а **Symbol Linking** поместит найденные пути только в **Impact Radius** и выдаст рекомендательные подсказки для пустой **Write Surface**, чтобы разработчик явно указал файлы до подготовки **Track Slot**».
>
> **Разработчик:** «Подожди, а если у **TaskNode** уже явно задана **Write Surface**, и при этом текст упоминает базовую модель данных из **Spine File**?»
> **Эксперт домена:** «Поскольку **Symbol Linking** никогда не изменяет **Write Surface**, косвенно упомянутый **Spine File** попадёт строго в **Impact Radius**, не создавая ложного **ConflictEdge**. И помни: пока **Status Tracker** сверяется по правилам **SDD Kit**, общий **Protected Contract** для **Epic** заблокирован (**только чтение**) **во время Wave**».

### 2. Планирование коллизий без пересечения файлов

> **Разработчик:** «Почему два **TaskNode**, у которых в **Write Surface** входит один и тот же **Additive Registry**, попали **в одной Wave**, а две задачи с разными по имени файлами в папке миграций оказались **в разных Wave**?»
> **Эксперт домена:** «**Additive Registry** допускает параллельные добавления, потому что **на Barrier Checkpoint (при слиянии)** их детерминированно сведёт **AST Registry Merger**. А папка миграций — это **Spine Bucket**: попадание её файлов в **Write Surface** разных задач создаёт риск **Type-2 Collision** по номерам версий, поэтому ядро ставит их **в разных Wave в заданном порядке** через **направленное ConflictEdge**».
>
> **Разработчик:** «А две задачи, затрагивающие совершенно разные **Standard Module**, которые даже не импортируют друг друга?»
> **Эксперт домена:** «Они идут **в одной Wave**, если только обе не заявляют один и тот же **Namespace Token** — например, одинаковый флаг командной строки или HTTP-маршрут, что даёт **ненаправленное ConflictEdge** и ставит их **в разных Wave**. А вот при общем **Standard Module** запуск **в одной Wave** допускается только при **Intra-File Function Isolation**».

### 3. Изоляция слотов и динамическая эскалация границ

> **Разработчик:** «Мы завершили **Wave 0** и запустили трёх **Track Worker** в их **Track Slot**. Посередине работы один из них понимает, что обязан поправить утилиту, заблокированную соседним **WaveTrack**».
> **Эксперт домена:** «**Scope Guard** немедленно заблокирует запись по правилам **LockManifest**. Вместо попытки обхода **Track Worker** инициирует **Scope Escalation** и останавливает модификацию этого файла».
>
> **Разработчик:** «Это сломает всю текущую **Wave**?»
> **Эксперт домена:** «Вовсе нет. **На Barrier Checkpoint (до слияния)** ядро добавит запрошенный файл в **Write Surface** эскалированного **TaskNode** и автоматически перепланирует его в следующую **Wave** в составе **WavePlan**; здоровые соседние треки затем спокойно вольются в главную ветку».

### 4. Частичный барьерный мердж, восстановление и откат

> **Разработчик:** «На **Barrier Checkpoint** прошёл **Pre-Merge AST Diff Gate**, и **Monotonic Status Merger** свёл **Status Tracker**, но общий **Checkpoint Quality Gate** упал. Мы теряем работу всех трёх треков?»
> **Эксперт домена:** «Нет — от этого защищает **Partial Barrier Merge**. **Culprit Isolation** последовательно повторно применяет каждую **Track Branch** поверх принятого здорового префикса, фиксирует здоровые ветки и изолирует сбойный **WaveTrack**».
>
> **Разработчик:** «А что станет с кодом, который уже успел написать сбойный **Track Worker**?»
> **Эксперт домена:** «До сброса **Track Slot** ядро сохранит его коммиты в **Safety Backup Branch**, сбросит **TaskStatus** этого **TaskNode** и подложит **Barrier Feedback** в **Track Context** следующей **Wave**. Если бы мы отменили волну **до Barrier Checkpoint**, это был бы **Wave Abort**; если бы баг всплыл **после слияния Wave**, мы выполнили бы **LIFO Wave Rollback**».

### 5. Упреждение скрытых дубликатов и внешние контракты

> **Разработчик:** «Что если две задачи обе собираются с нуля написать новый хелпер нормализации путей? Функции ещё не существуют в коде, поэтому статический **Impact Radius** показывает ноль пересечений».
> **Эксперт домена:** «В планируемом контуре паспортов намерений каждая задача получает **TaskIntentVector** с описанием предлагаемых утилит и инвариантов. Опциональный **Intent Collision Classifier** сравнит эти паспорта и добавит упреждающее **ConflictEdge** — либо предложит вынести общий хелпер в **Wave 0** — ещё до запуска **Track Worker**».
>
> **Разработчик:** «А где живут бенчмарки моделей, выбор глубины рассуждений и аналитика затрат токенов?»
> **Эксперт домена:** «За пределами этого ядра. Мы экспортируем **TaskStructuralSignals** в **WavePlan**, принимаем внешние решения о моделях через **Routing Override** (откатываясь на **EffortTier** лишь при его отсутствии) и записываем **Run Manifest** **на Barrier Checkpoint (до слияния)** для внешних систем наблюдаемости».

---

## Разрешённые двусмысленности (Flagged ambiguities)

- **Смешение «Track» / «Worktree» (разрешено):** ранее одним словом называли три разных понятия. Разведено: **WaveTrack** — логическое назначение на одну **Wave**; **Track Slot** — постоянная физическая директория рабочей копии на диске; **Track Branch** — временная ветка контроля версий на одну **Wave**.
- **«Story» / «Ticket» / «Issue» против `TaskNode` (разрешено):** внешние **SDD Kit** называют единицы работы историями, тикетами или задачами, а в части сериализованных манифестов для обратной совместимости сохранены старые ключи. Внутри домена единственным каноническим термином является **TaskNode**.
- **«Blast radius» против `Impact Radius` и `LockManifest` (разрешено):** ранее словосочетание перегружалось и для распространения изменений по графу вызовов, и для периметра блокировки записи. Разведено: **Impact Radius** — семантическая окрестность графа вызовов/импортов вокруг **Write Surface**; **LockManifest** (под контролем **Scope Guard**) — периметр допустимой записи внутри **Track Slot**.
- **`Spine File` против `Spine Bucket`, `Standard Module` и `Additive Registry` (разрешено):** **Spine File** и **Spine Bucket** ставят задачи **в разных Wave в заданном порядке** через **направленное ConflictEdge** (один файл ядра против одного последовательно нумеруемого каталога); **Standard Module** ставит задачи **в разных Wave** через **ненаправленное ConflictEdge**, если не выполняется **Intra-File Function Isolation**; **Additive Registry** допускает задачи **в одной Wave** со сведением через **AST Registry Merger**.
- **`Type-1 Collision` против `Type-2 Collision` (разрешено):** **Type-1 Collision** — текстовый конфликт слияния из-за общего **Standard Module** в **Write Surface** без **Intra-File Function Isolation**; **Type-2 Collision** сливается чисто без текстовых маркеров, но ломает семантику в классах A–H (**Impact Radius**, **Spine Bucket**, **Namespace Token**, **Pre-Merge AST Diff Gate** и **Intent Collision Classifier**).
- **`Scope Escalation` против `Barrier Feedback` (разрешено):** **Scope Escalation** инициируется *самим **Track Worker** **во время Wave*** при блокировке со стороны **LockManifest** и разрешается **на Barrier Checkpoint (до слияния)**; **Barrier Feedback** формируется *ядром на **Barrier Checkpoint*** (до/при/после слияния) при отказе на **Pre-Merge AST Diff Gate**, при слиянии или на **Checkpoint Quality Gate**.
- **`Wave Abort` против `LIFO Wave Rollback` (разрешено):** **Wave Abort** выполняется **до Barrier Checkpoint** для отмены *ещё не слитой* **Wave** внутри **Track Slot** без изменения главной ветки; **LIFO Wave Rollback** выполняется **после слияния Wave** для транзакционного отката последней *уже слитой* **Wave** с сохранением **Safety Backup Branch** и сбросом **TaskStatus**.
- **`EffortTier` против `Routing Override` и внешних систем фабрики (разрешено):** конкретные внешние продукты маршрутизации моделей и наблюдаемости принадлежат отдельным ограниченным контекстам за пределами этого глоссария. Данный домен владеет только своими узкими контрактами (**TaskStructuralSignals**, **Routing Override**, **Run Manifest**) и сохраняет **EffortTier** строго как грубую подсказку по умолчанию.
