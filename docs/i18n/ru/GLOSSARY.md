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
Множество файлов репозитория, чтение или импорт которых требуется при исполнении **TaskNode** без права их модификации.
_Avoid_: context files
Code: `TaskNode.read_files` (wire: `"read_files"`)

**Status Tracker**:
Разделяемый артефакт внешнего **SDD Kit**, фиксирующий текущий **TaskStatus** каждого **TaskNode**.
Rule: Он обновляется либо параллельными процессами **Track Worker** (со сведением через **Monotonic Status Merger**), либо централизованно через **Kit Adapter** на **Barrier Checkpoint**.
_Avoid_: status file, progress log, backlog file
Code: `SDDAdapterProtocol.get_status_files`, `SDDAdapterProtocol.reset_tasks_status`

**Protected Contract**:
Общий проектный, архитектурный или конфигурационный артефакт внешнего **SDD Kit**, остающийся вне параллельных правок на время **Wave**.
Rule: Он обновляется только на главной ветке за пределами параллельного исполнения (в **Wave 0** или между **Wave**) и блокируется в режиме чтения для каждого **Track Worker** на всю длительность **Wave**.
_Avoid_: locked spec, static doc
Code: `SDDAdapterProtocol.get_forbidden_files`, `LockManifest.forbidden_files` (wire: `"forbidden_files"`)

### 2. Таксономия файлов и граф конфликтов

**FileRole**:
Архитектурная классификация файла репозитория — **Spine File**, **Additive Registry** или **Standard Module**, — определяющая допустимость его параллельного включения в **Write Surface** нескольких **TaskNode** одной **Wave**.
_Avoid_: file type, module category
Code: `FileRole`, `ASTHotspotScanner.classify_file`, `BSPWaveScheduler.get_file_role`

**Spine File**:
Фундаментальный модуль схемы данных, контрактов или высокосвязного ядра системы, включение которого в **Write Surface** нескольких **TaskNode** требует их строгой последовательной сериализации по разным **Wave**.
_Avoid_: core file, shared file, bottleneck
Code: `FileRole.SPINE`, `DEFAULT_CONTRACT_GLOBS`, `is_contract_file`

**Spine Bucket**:
Каталог последовательно нумеруемых артефактов (например, миграций схемы или записей архитектурных решений), файлы которого из **Write Surface** разных **TaskNode** сериализуются в разные **Wave** даже при несовпадающих именах.
_Avoid_: migration folder, locked directory
Code: `DEFAULT_SPINE_BUCKET_GLOBS`, `extract_spine_bucket`

**Additive Registry**:
Модуль-точка входа, который может одновременно входить в **Write Surface** нескольких **TaskNode** в рамках одной **Wave** для независимых регистраций или экспортов символов, детерминированно сводимых через **AST Registry Merger**.
_Avoid_: shared router, union file
Code: `FileRole.ADDITIVE_REGISTRY`, `is_python_registry_candidate`

**Standard Module**:
Обычный модуль бизнес-логики, представления или тестов, для которого любое пересечение **Write Surface** двух **TaskNode** запрещает их запуск в одной **Wave**, если не выполняется **Intra-File Function Isolation**.
_Avoid_: regular file, leaf file
Code: `FileRole.STANDARD`

**Intra-File Function Isolation**:
Условие, при котором изменения в **Write Surface** двух **TaskNode** затрагивают разные существующие функции внутри одного **Standard Module** без прямых или транзитивных связей вызова между ними внутри файла.
Rule: Изоляция требует подключённого AST-сканера, статически проверяющего граф вызовов модуля; без AST-сканера планировщик действует по принципу fail-closed и разводит задачи по разным **Wave**.
_Avoid_: line-level scope, function lock
Code: `ASTHotspotScanner.are_functions_isolated`, `BSPWaveScheduler._has_isolated_function_scope`

**Symbol Linking**:
Статическое разрешение имён классов, функций и модулей, упомянутых в спецификации **TaskNode**, в пути к файлам репозитория.
Rule: Найденные файлы дополняют пустую **Write Surface**, а при уже явно заданной **Write Surface** попадают только в **Impact Radius** во избежание ложной сериализации.
_Avoid_: fuzzy matching, text search
Code: `ASTHotspotScanner.link_tasks`, `ASTHotspotScanner.resolve_symbols_in_text`

**Impact Radius**:
Окрестность графа вызовов и импортов вокруг **Write Surface** конкретного **TaskNode**, охватывающая зависимые модули, которые могут быть семантически затронуты изменениями в этих файлах.
_Avoid_: blast radius, dependency tree
Code: `TaskNode.impact_files`, `CRGSidecarAdapter.compute_impact_files`, `ASTHotspotScanner.get_importers`

**Namespace Token**:
Глобальный идентификатор внешнего интерфейса системы — флаг командной строки, переменная окружения или HTTP-маршрут, — заявленный в спецификации **TaskNode**.
Rule: Совпадение **Namespace Token** у двух задач порождает **Type-2 Collision** и блокирующее ребро **ConflictEdge** даже при непересекающихся **Write Surface**.
_Avoid_: global key, symbol name
Code: `TaskNode.namespace_tokens`, `ASTHotspotScanner.extract_namespace_tokens`, `ConflictType.NAMESPACE_COLLISION`

**Type-1 Collision**:
Прямое пересечение **Write Surface** двух **TaskNode** за пределами исключений **Spine File**, **Additive Registry** и **Intra-File Function Isolation**, приводящее к текстовым маркерам конфликта слияния при параллельном исполнении.
_Avoid_: git conflict, file overlap
Code: `ConflictType.DIRECT_COLLISION`, `BSPWaveScheduler.build_edges`

**Type-2 Collision**:
Семантический конфликт второго рода — также именуемый *семантической мердж-бомбой (Semantic Merge-Bomb)*, — при котором параллельные **Track Branch** сливаются чисто без текстовых маркеров конфликта, но нарушают компиляцию, типизацию, инварианты или архитектуру в рамках восьми взаимоисключающих классов (A–H, см. `ARCHITECTURE.md`).
_Avoid_: silent bug, logical conflict
Code: `ConflictType.SEMANTIC_COLLISION`, `ConflictType.SPINE_ORDER`, `ConflictType.NAMESPACE_COLLISION`

**ConflictEdge**:
Ограничивающее ребро между двумя **TaskNode** в графе конфликтов ядра, запрещающее размещать их в одной **Wave**.
Rule: Бывает *направленным ребром порядка* (при явной зависимости, общем **Spine File** или **Spine Bucket**) либо *ненаправленным ребром несовместимости* (при **Type-1 Collision** или **Type-2 Collision**).
_Avoid_: dependency link, blocker
Code: `ConflictEdge`, `ConflictType`, `BSPWaveScheduler.build_edges`

### 3. Планирование волн и изоляция слотов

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
Логическое назначение одного или нескольких последовательных **TaskNode** в конкретный **Track Slot** на время одной **Wave**.
_Avoid_: slot, worktree, thread, lane
Code: `WaveTrack`

**Track Slot**:
Постоянная физическая директория рабочей копии на диске, разделяющая тяжёлые зависимости окружения с главным репозиторием и переиспользуемая между **Wave** через сброс на месте без удаления каталога.
_Avoid_: ephemeral worktree, track, container
Code: `WorktreeManager.worktree_path_for_track`, `WorktreeManager.sync_environment`

**Track Branch**:
Изолированная ветка системы контроля версий, привязанная к **Track Slot** на время активной **Wave** и интегрируемая в главную ветку на **Barrier Checkpoint**.
_Avoid_: feature branch, task branch
Code: `WorktreeManager.branch_name_for_track`, `TrackManifestEntry.branch`

**Track Worker**:
Изолированный агентный процесс верхнего уровня, запущенный непосредственно в рабочей директории конкретного **Track Slot** для выполнения назначенного **WaveTrack** под управлением **Track Context** и **LockManifest**.
_Avoid_: subagent, background thread, worker agent
Code: `AutopilotLauncher`, `WaveRunner`, `SingleShotExecutionPolicy`

**Track Context**:
Операционный брифинг внутри **Track Slot**, сообщающий **Track Worker** назначенный **WaveTrack**, допустимую **Write Surface**, заблокированные соседние файлы и накопленный **Barrier Feedback**.
_Avoid_: worker prompt, context dump
Code: `WorktreeManager.render_track_context_md`, `WorktreeManager.inject_track_boundary`

**LockManifest**:
Машиночитаемый периметр безопасности внутри **Track Slot** под контролем **Scope Guard**, задающий разрешённые шаблоны записи, разделяемые **Additive Registry**, запрещённые файлы соседей или **Protected Contract** и изолированные ресурсы среды.
_Avoid_: permission file, acl config, blast radius
Code: `LockManifest`, `WorktreeManager.build_lock_manifest`, `find_lock_manifest`

**Scope Guard**:
Механизм принудительной изоляции внутри **Track Slot**, перехватывающий файловые и командные операции **Track Worker** и выставляющий блокировки файловой системы для запрета записи за пределами **LockManifest**.
_Avoid_: sandbox, linter, firewall
Code: `HookDecision`, `evaluate_tool_access`, `configure_claude_settings`

**Scope Escalation**:
Штатный протокол динамического расширения границ задачи при обращении **Track Worker** к файлу, запрещённому в **LockManifest**.
Rule: Во время **Wave** **Track Worker** останавливает правку и фиксирует запрос расширения; на **Barrier Checkpoint** ядро добавляет файл в **Write Surface** этого **TaskNode** и переносит его в последующую **Wave**.
_Avoid_: lock violation, barrier NACK, permission error
Code: `record_scope_escalation`, `WorktreeManager.check_scope_escalations`, `TaskStatus.ESCALATED_DEFERRED`

### 4. Барьерное слияние и самовосстановление

**Barrier Checkpoint**:
Точка синхронизации в конце **Wave**, где каждая **Track Branch** проходит аудит **LockManifest**, анализ **Pre-Merge AST Diff Gate** и проверку **Checkpoint Quality Gate** перед переходом к следующей **Wave**.
_Avoid_: sync point, release gate, merge step
Code: `WorktreeManager.verify_wave`, `WorktreeManager.merge_wave`

**Pre-Merge AST Diff Gate**:
Статический анализатор диффов параллельных **Track Branch**, выполняемый на этапе **Barrier Checkpoint** *до* слияния в главную ветку для перехвата структурных **Type-2 Collision**.
_Avoid_: linter, pre-commit hook
Code: `run_pre_merge_ast_diff_gate`, `ASTGateFinding`

**Checkpoint Quality Gate**:
Стек-независимая проектная проверка качества (автотесты, статическая проверка типов, линтер), выполняемая на **Barrier Checkpoint** для подтверждения работоспособности интегрированной главной ветки.
_Avoid_: ci script, smoke test
Code: `Wave.checkpoint_gates`, `resolve_checkpoint_gates`

**Monotonic Status Merger**:
Детерминированный трёхсторонний мерджер для артефактов **Status Tracker**, выбирающий максимальный ранг **TaskStatus** между базой и сливаемыми ветками и гарантирующий бесконфликтное сведение статусов.
_Avoid_: yaml resolver, git union merge
Code: `get_status_merger`, `merge_sprint_status_yaml`, `merge_markdown_task_checklists`

**AST Registry Merger**:
Детерминированный трёхсторонний синтаксический мерджер для файлов **Additive Registry**, объединяющий непересекающиеся импорты, экспорты и новые верхнеуровневые определения, но завершающийся отказом (fail-closed) в **Partial Barrier Merge** при мутации существующих определений или коллизии символов.
_Avoid_: text merger, regex merger
Code: `merge_python_additive_registry`, `is_python_registry_candidate`

**Partial Barrier Merge**:
Режим барьерной интеграции, при котором здоровые коммиты **Track Branch** инкрементально фиксируются в главной ветке, а сбойные **WaveTrack** изолируются и откладываются без потери работы здоровых соседей.
_Avoid_: best-effort merge, cherry-pick
Code: `PartialMergeOutcome`, `WorktreeManager.merge_wave`

**Culprit Isolation**:
Детерминированная процедура локализации виновника на **Barrier Checkpoint**, выявляющая **WaveTrack**, который сломал объединённый **Checkpoint Quality Gate**, путём последовательного повторного слияния кандидатных **Track Branch** поверх уже принятого здорового префикса.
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
Отмена *ещё не слитой* активной **Wave**, сбрасывающая все рабочие копии **Track Slot** к текущему состоянию главной ветки без изменения самой главной ветки и истории ранее завершённых **Wave**.
_Avoid_: wave rollback, git reset
Code: `WorktreeManager.abort_wave`, `WorktreeRollbackManager.abort_wave`

**LIFO Wave Rollback**:
Транзакционный откат последней *уже слитой* **Wave** строго в порядке «последняя вошла — первой вышла» (Last-In-First-Out) с сохранением **Safety Backup Branch**, возвратом главной ветки к добарьерному коммиту и восстановлением **TaskStatus** через **Kit Adapter**.
_Avoid_: git revert, wave abort
Code: `LIFORollbackViolationError`, `WorktreeRollbackManager.rollback_wave`

### 5. Политики исполнения и внешние контракты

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
*(Планируемый контракт)* Опциональный попарный классификатор, сопоставляющий паспорта **TaskIntentVector** несвязанных по файлам **TaskNode** при построении **WavePlan** для добавления упреждающего **ConflictEdge** против скрытых **Type-2 Collision**.
_Avoid_: llm planner, duplicate checker
Code: —

**Bounded Cyclic Review**:
Политика автономного исполнения **WaveTrack**, в которой **Track Worker** и независимый ревьюер работают в ограниченном бюджете итераций с заморозкой кода при квалифицированном вердикте и гашением циклических осцилляций правок.
_Avoid_: infinite agent loop, parent polling
Code: `BoundedCyclicReviewPolicy`, `IterationDirective`, `ReviewVerdict`

**Run Manifest**:
Структурированный реестр фактов исполнения, записываемый на **Barrier Checkpoint** строго до сброса **Track Slot** и фиксирующий хэши коммитов, изменённые файлы, предотвращённые **ConflictEdge** и идентификаторы сессий **Track Worker** для аудита и внешней наблюдаемости.
_Avoid_: telemetry log, trace dump
Code: `WaveRunManifest`, `harvest_wave_manifest`, `save_wave_manifest`

---

## Связи сущностей (Relationships)

- В одном репозитории могут сосуществовать артефакты нескольких **SDD Kit**; ядро активирует один **SDD Kit** и выдаёт диагностику о сосуществовании остальных.
- Каждый **SDD Kit** обслуживается ровно одним **Kit Adapter**, который переводит его артефакты в **TaskNode** (сгруппированные по **Epic**), определяет его **Status Tracker** и защищает его **Protected Contract**.
- Каждый **TaskNode** обладает **TaskStatus**, **Write Surface**, **Read Surface** и **TaskStructuralSignals**; **Symbol Linking** расширяет его **Write Surface**, если она пуста, либо дополняет **Impact Radius**, если **Write Surface** уже задана явно.
- Каждый файл репозитория получает **FileRole** (**Spine File**, **Additive Registry** или **Standard Module**), а каталоги последовательных артефактов объединяются в **Spine Bucket**.
- Пересечение **Write Surface** порождает **Type-1 Collision**, если не относится к **Spine File** или не снято через **Additive Registry** либо **Intra-File Function Isolation**; семантические пересечения по **Impact Radius**, **Spine Bucket**, **Namespace Token** или **TaskIntentVector** порождают **Type-2 Collision**.
- Каждая зависимость, **Type-1 Collision** и добарьерная **Type-2 Collision** (включая предсказания **Intent Collision Classifier**) превращается в **ConflictEdge** внутри **WavePlan**.
- **WavePlan** распределяет 100% незавершённых **TaskNode** по упорядоченным **Wave**, которым предшествует **Wave 0**.
- Каждая **Wave** состоит из взаимно бесконфликтных **WaveTrack**; каждый **WaveTrack** закрепляется за одним постоянным **Track Slot**, одной **Track Branch**, одним **Track Worker**, одним **Track Context** и одним **LockManifest** под контролем **Scope Guard**.
- **Scope Escalation**, зафиксированный в ходе **Wave**, обрабатывается на **Barrier Checkpoint**: расширяет **Write Surface** затронутого **TaskNode** и переносит его в последующую **Wave**; сбой на **Barrier Checkpoint** изолирует виновника через **Partial Barrier Merge** и **Culprit Isolation**, сохраняет его код в **Safety Backup Branch** и передаёт **Barrier Feedback** в **Track Context** следующей **Wave**.
- Каждая **Wave** завершается на **Barrier Checkpoint**, проходя **Pre-Merge AST Diff Gate**, **Monotonic Status Merger**, **AST Registry Merger** и **Checkpoint Quality Gate**, после чего записывается **Run Manifest** до сброса **Track Slot**.
- До слияния на **Barrier Checkpoint** активная **Wave** отменяется через **Wave Abort**; после интеграции в главную ветку последняя **Wave** откатывается через **LIFO Wave Rollback**.
- **TaskStructuralSignals** экспортируются наружу внешним системам маршрутизации, **Routing Override** поступает внутрь поверх **EffortTier** при запуске **Track Worker**, а **Run Manifest** экспортируется наружу для аудита и систем наблюдаемости.

---

## Примеры диалогов (Example dialogue)

### 1. Многокитовость, контракты и связывание символов

> **Разработчик:** «В репозитории остались старые артефакты одного **SDD Kit**, а актуальные задачи ведутся в другом **SDD Kit**. К тому же в описаниях новых **TaskNode** вообще нет путей к файлам — только названия классов».
> **Эксперт домена:** «Ядро обнаружит оба **SDD Kit**, активирует только тот, где есть незавершённые **TaskNode**, и выдаст диагностику о сосуществовании. Его **Kit Adapter** загрузит задачи, а **Symbol Linking** преобразует имена классов в пути внутри пустой **Write Surface**».
>
> **Разработчик:** «Подожди, а если у **TaskNode** уже явно задана **Write Surface**, и при этом текст упоминает базовую модель данных из **Spine File**?»
> **Эксперт домена:** «Поскольку **Write Surface** уже заполнена, **Symbol Linking** добавит косвенно упомянутый **Spine File** только в **Impact Radius**, не блокируя **Write Surface**. И помни: пока **Status Tracker** сверяется по правилам **SDD Kit**, общий **Protected Contract** для **Epic** заблокирован в режиме чтения до конца **Wave**».

### 2. Планирование коллизий без пересечения файлов

> **Разработчик:** «Почему два **TaskNode**, у которых в **Write Surface** входит один и тот же **Additive Registry**, попали в одну **Wave**, а две задачи с разными по имени файлами в папке миграций развели по разным волнам?»
> **Эксперт домена:** «**Additive Registry** допускает параллельные добавления, потому что на барьере их детерминированно сведёт **AST Registry Merger**. А папка миграций — это **Spine Bucket**: попадание её файлов в **Write Surface** разных задач создаёт риск **Type-2 Collision** по номерам версий, поэтому ядро добавляет направленное **ConflictEdge**».
>
> **Разработчик:** «А две задачи, затрагивающие совершенно разные **Standard Module**, которые даже не импортируют друг друга?»
> **Эксперт домена:** «Они идут параллельно, если только обе не заявляют один и тот же **Namespace Token** — например, одинаковый флаг командной строки или HTTP-маршрут, что даёт ненаправленное **ConflictEdge**. А вот при общем **Standard Module** параллельный запуск допускается только при **Intra-File Function Isolation**».

### 3. Изоляция слотов и динамическая эскалация границ

> **Разработчик:** «Мы завершили **Wave 0** и запустили трёх **Track Worker** в их **Track Slot**. Посередине работы один из них понимает, что обязан поправить утилиту, заблокированную соседним **WaveTrack**».
> **Эксперт домена:** «**Scope Guard** немедленно заблокирует запись по правилам **LockManifest**. Вместо попытки обхода **Track Worker** инициирует **Scope Escalation** и останавливает модификацию этого файла».
>
> **Разработчик:** «Это сломает всю текущую **Wave**?»
> **Эксперт домена:** «Вовсе нет. На **Barrier Checkpoint** здоровые соседние треки спокойно вольются в главную ветку. Ядро добавит запрошенный файл в **Write Surface** эскалированного **TaskNode** и автоматически перепланирует его в следующую **Wave** в составе **WavePlan**».

### 4. Частичный барьерный мердж, восстановление и откат

> **Разработчик:** «На **Barrier Checkpoint** прошёл **Pre-Merge AST Diff Gate**, и **Monotonic Status Merger** свёл **Status Tracker**, но общий **Checkpoint Quality Gate** упал. Мы теряем работу всех трёх треков?»
> **Эксперт домена:** «Нет — от этого защищает **Partial Barrier Merge**. **Culprit Isolation** последовательно повторно применяет каждую **Track Branch** поверх принятого здорового префикса, фиксирует здоровые ветки и изолирует сбойный **WaveTrack**».
>
> **Разработчик:** «А что станет с кодом, который уже успел написать сбойный **Track Worker**?»
> **Эксперт домена:** «До сброса **Track Slot** ядро сохранит его коммиты в **Safety Backup Branch**, сбросит **TaskStatus** этого **TaskNode** и подложит **Barrier Feedback** в **Track Context** следующей **Wave**. Если бы мы отменили волну до слияния, это был бы **Wave Abort**; если бы баг всплыл *после* интеграции волны, мы выполнили бы **LIFO Wave Rollback**».

### 5. Упреждение скрытых дубликатов и внешние контракты

> **Разработчик:** «Что если две задачи обе собираются с нуля написать новый хелпер нормализации путей? Функции ещё не существуют в коде, поэтому статический **Impact Radius** показывает ноль пересечений».
> **Эксперт домена:** «В планируемом контуре паспортов намерений каждая задача получает **TaskIntentVector** с описанием предлагаемых утилит и инвариантов. Опциональный **Intent Collision Classifier** сравнит эти паспорта и добавит упреждающее **ConflictEdge** — либо предложит вынести общий хелпер в **Wave 0** — ещё до запуска **Track Worker**».
>
> **Разработчик:** «А где живут бенчмарки моделей, выбор глубины рассуждений и аналитика затрат токенов?»
> **Эксперт домена:** «За пределами этого ядра. Мы экспортируем **TaskStructuralSignals** в **WavePlan**, принимаем внешние решения о моделях через **Routing Override** (откатываясь на **EffortTier** лишь при его отсутствии) и записываем **Run Manifest** на барьере для внешних систем наблюдаемости».

---

## Разрешённые двусмысленности (Flagged ambiguities)

- **Смешение «Track» / «Worktree» (разрешено):** ранее одним словом называли три разных понятия. Разведено: **WaveTrack** — логическое назначение внутри одной **Wave**; **Track Slot** — постоянная физическая директория рабочей копии на диске; **Track Branch** — временная ветка контроля версий на время этой **Wave**.
- **«Story» / «Ticket» / «Issue» против `TaskNode` (разрешено):** внешние **SDD Kit** называют единицы работы историями, тикетами или задачами, а в части сериализованных манифестов для обратной совместимости сохранены старые ключи. Внутри домена единственным каноническим термином является **TaskNode**.
- **«Blast radius» против `Impact Radius` и `LockManifest` (разрешено):** ранее словосочетание перегружалось и для распространения изменений по графу вызовов, и для периметра блокировки записи. Разведено: **Impact Radius** — семантическая окрестность графа вызовов/импортов вокруг **Write Surface**; **LockManifest** (под контролем **Scope Guard**) — периметр допустимой записи внутри **Track Slot**.
- **`Spine File` против `Spine Bucket` и `Additive Registry` (разрешено):** **Spine File** сериализует правки одного высокосвязного существующего файла; **Spine Bucket** сериализует правки или создание *разных по имени* файлов внутри одного последовательно нумеруемого каталога; **Additive Registry** допускает конкурентные добавления в одной **Wave** со сведением через **AST Registry Merger**.
- **`Type-2 Collision` против графового ребра по `Impact Radius` (разрешено):** пересечение по **Impact Radius** — лишь один из механизмов (преимущественно Класс A) внутри общей 8-классовой таксономии **Type-2 Collision** (Классы A–H), которая также включает **Spine Bucket**, **Namespace Token**, проверки **Pre-Merge AST Diff Gate** и предсказания **Intent Collision Classifier**.
- **`Scope Escalation` против `Barrier Feedback` (разрешено):** **Scope Escalation** инициируется *самим **Track Worker** во время **Wave*** при блокировке со стороны **LockManifest** и разрешается на **Barrier Checkpoint**; **Barrier Feedback** формируется *ядром на **Barrier Checkpoint*** при отказе слияния, **Pre-Merge AST Diff Gate** или **Checkpoint Quality Gate**.
- **`Wave Abort` против `LIFO Wave Rollback` (разрешено):** **Wave Abort** отменяет *ещё не слитую* **Wave** внутри **Track Slot**, не затрагивая главную ветку; **LIFO Wave Rollback** транзакционно откатывает последнюю *уже слитую* **Wave** на главной ветке с созданием **Safety Backup Branch** и сбросом **TaskStatus**.
- **`EffortTier` против `Routing Override` и внешних систем фабрики (разрешено):** конкретные внешние продукты маршрутизации моделей и наблюдаемости принадлежат отдельным ограниченным контекстам за пределами этого глоссария. Данный домен владеет только своими узкими контрактами (**TaskStructuralSignals**, **Routing Override**, **Run Manifest**) и сохраняет **EffortTier** строго как грубую подсказку по умолчанию.
