# 🧭 SDD-Parallel — Публичный Design Q&A

<p align="center">
  <b>🌐 Язык:</b>
  <a href="../../DESIGN_QA.md">English</a> |
  <b>Русский</b>
</p>

Краткие инженерные ответы на вопрос *«почему система устроена именно так»*, сформулированные строго в терминах доменного словаря [`GLOSSARY.md`](GLOSSARY.md) и со ссылками на [`ARCHITECTURE.md`](ARCHITECTURE.md).

---

## 1. Планирование и 8-классовая защита от коллизий

### Q1. Зачем разделять **Spine File**, **Spine Bucket** и **Additive Registry**, вместо того чтобы блокировать все общие файлы?

Одинаковая блокировка всех разделяемых файлов либо создаёт ложные узкие места, либо пропускает поломки критических контрактов. **Spine File** (схемы данных, контракты или высокосвязные модули с `fan-in >= 5`) и **Spine Bucket** (каталоги последовательно нумеруемых артефактов вроде миграций или записей архитектурных решений) требуют строгой сериализации по разным **Wave** через направленное ребро **ConflictEdge** (`SPINE_ORDER`), даже если имена файлов внутри **Spine Bucket** различаются. Напротив, **Additive Registry** (`cli.py`, `__init__.py`) безопасно допускает конкурентные добавления в одной **Wave**, поскольку **AST Registry Merger** детерминированно сводит непересекающиеся импорты и верхнеуровневые определения на **Barrier Checkpoint**.

- **См.:** [`ARCHITECTURE.md` §2.1 — Три класса `FileRole` в кодовой базе](ARCHITECTURE.md#21-три-класса-filerole-в-кодовой-базе) · **Code:** `FileRole`, `DEFAULT_SPINE_BUCKET_GLOBS`, `extract_spine_bucket`, `is_python_registry_candidate`

### Q2. Когда два **TaskNode** могут редактировать один **Standard Module** в одной **Wave** и почему **Intra-File Function Isolation** работает по принципу fail-closed?

Пересечение **Write Surface** двух **TaskNode** в обычном **Standard Module** порождает **Type-1 Collision** (`DIRECT_COLLISION`) и разводит задачи по разным **Wave**. Параллельный запуск в одной **Wave** допускается только при выполнении **Intra-File Function Isolation**: обе задачи явно указывают разные существующие функции внутри этого модуля, а статический AST-анализ подтверждает отсутствие прямых или транзитивных связей вызова между ними внутри файла. Если AST-сканер не подключён, планировщик срабатывает по принципу fail-closed (`False`) и сериализует задачи по разным волнам, не допуская непроверенной параллельной правки одного модуля.

- **См.:** [`ARCHITECTURE.md` §2.2 — Трехпроходный AST-конвейер](ARCHITECTURE.md#22-трехпроходный-ast-конвейер-symbol-linking-и-экстрактор-токенов-asthotspotscanner) · **Code:** `ASTHotspotScanner.are_functions_isolated`, `BSPWaveScheduler._has_isolated_function_scope`

### Q3. Как две задачи с непересекающимися **Write Surface** всё равно блокируют друг друга через **Namespace Token**?

Два **TaskNode** могут редактировать совершенно разные **Standard Module**, которые даже не импортируют друг друга, но всё равно сломать сборку, заявив один и тот же глобальный идентификатор внешнего интерфейса. На этапе пре-флайта ядро извлекает для каждой задачи заявленные **Namespace Token** — флаги командной строки, переменные окружения или HTTP-маршруты, — игнорируя отрицаемые ограничения и секции только для чтения. Совпадение **Namespace Token** у двух задач порождает ненаправленное ребро **ConflictEdge** (`NAMESPACE_COLLISION`), предотвращая **Type-2 Collision** класса D до старта любого **Track Worker**.

- **См.:** [`ARCHITECTURE.md` §2.3 — Типы рёбер конфликтов](ARCHITECTURE.md#23-типы-рёбер-конфликтов-conflictedge) · **Code:** `TaskNode.namespace_tokens`, `ASTHotspotScanner.extract_namespace_tokens`, `ConflictType.NAMESPACE_COLLISION`

### Q4. Почему **Symbol Linking** по-разному обрабатывает пустую и уже заполненную **Write Surface**?

Когда в спецификации **TaskNode** не указаны пути к файлам, **Symbol Linking** разрешает упомянутые имена классов, функций и модулей напрямую в **Write Surface**, чтобы не пропустить скрытые пересечения. Но если у **TaskNode** уже явно задана **Write Surface**, добавление в неё каждой упомянутой модели данных привело бы к ложной сериализации задач, которые лишь *читают* **Spine File**. Поэтому в таком случае найденные файлы попадают только в **Impact Radius** и формируют семантическое **ConflictEdge** лишь тогда, когда другая задача реально *меняет* этот модуль.

- **См.:** [`ARCHITECTURE.md` §2.2 — Трехпроходный AST-конвейер](ARCHITECTURE.md#22-трехпроходный-ast-конвейер-symbol-linking-и-экстрактор-токенов-asthotspotscanner) · **Code:** `ASTHotspotScanner.link_tasks`, `ASTHotspotScanner.resolve_symbols_in_text`, `CRGSidecarAdapter.compute_impact_files`

---

## 2. Изоляция рабочих слотов и рантайм-защита

### Q5. Зачем разделять **WaveTrack**, **Track Slot** и **Track Branch** вместо создания одноразовых worktree-каталогов под каждую волну?

Создание и удаление каталогов worktree на каждой **Wave** ломает открытые пути в IDE и заставляет заново пересобирать тяжёлые окружения вроде `.venv` и `node_modules`. Разделение понятий задаёт каждой сущности чёткий жизненный цикл: **WaveTrack** — логическое назначение задач на одну **Wave**, **Track Slot** — постоянная физическая директория на диске (`track-a`, `track-b`, ...), один раз связанная с общими зависимостями среды, а **Track Branch** — временная ветка Git, привязанная к слоту на время активной **Wave**. На границе волн каждый **Track Slot** сбрасывается на месте с постоянным $O(1)$ следом на диске.

- **См.:** [`ARCHITECTURE.md` §4.5 — Постоянные каталоги `Track Slot`](ARCHITECTURE.md#45-постоянные-каталоги-track-slot-track-id-и-in-place-reset-o1-footprint-adr-0003) · **Code:** `WaveTrack`, `WorktreeManager.worktree_path_for_track`, `WorktreeManager.branch_name_for_track`

### Q6. Как **Scope Guard** и **LockManifest** удерживают границы записи, если агент пытается обойти подсказки промпта?

Текстовые инструкции в **Track Context** сокращают лишние шаги LLM, но не гарантируют соблюдения границ под давлением задачи. Для детерминированного контроля каждый **Track Slot** получает машиночитаемый **LockManifest** (`.parallel-lock.json`), который **Scope Guard** обеспечивает на трёх уровнях в рантайме: перехват `PreToolUse` для инструментов записи, проверка shell-команд на паттерны записи/перенаправления и права ОС только на чтение (`chmod a-w`) на соседних и **Protected Contract** файлах, замаскированных через `.git/worktrees/<slot>/info/exclude`. Любая попытка записи вне **LockManifest** повторно перехватывается на **Barrier Checkpoint** до слияния.

- **См.:** [`ARCHITECTURE.md` §4.6 — Трёхуровневый `Scope Guard` и динамическая `Scope Escalation`](ARCHITECTURE.md#46-трёхуровневый-scope-guard-и-динамическая-scope-escalation) · **Code:** `LockManifest`, `HookDecision`, `evaluate_tool_access`, `WorktreeManager.build_lock_manifest`

### Q7. Чем **Scope Escalation** отличается от **Barrier Feedback** при выходе за границы или падении проверки?

**Scope Escalation** инициируется *самим **Track Worker** во время активной **Wave***, когда он понимает, что обязан изменить файл, запрещённый в **LockManifest**: воркер останавливает правку, фиксирует запрос расширения, а на **Barrier Checkpoint** ядро добавляет файл в **Write Surface** этого **TaskNode** и переносит его в следующую **Wave** без остановки здоровых соседей. В отличие от этого, **Barrier Feedback** формируется *ядром на **Barrier Checkpoint***, если **WaveTrack** не прошёл слияние, **Pre-Merge AST Diff Gate** или **Checkpoint Quality Gate**, передавая стадию сбоя, диагностику и ссылку на **Safety Backup Branch** в **Track Context** следующей **Wave**.

- **См.:** [`ARCHITECTURE.md` §4.6 — Трёхуровневый `Scope Guard` и динамическая `Scope Escalation`](ARCHITECTURE.md#46-трёхуровневый-scope-guard-и-динамическая-scope-escalation) · **Code:** `record_scope_escalation`, `WorktreeManager.check_scope_escalations`, `BarrierFeedback`, `load_barrier_feedback`

### Q8. Почему каждый **Track Worker** запускается как процесс уровня Depth 0 внутри своего **Track Slot**, а не как субагент внутри общей сессии?

Внутрисессионные субагенты делят одну рабочую директорию, общий `git status` и единый `HEAD`, что приводит к смешению диффов между задачами и ломает привязку **LockManifest** к `cwd`. Кроме того, агентные среды часто ограничивают глубину вложенности субагентов, лишая внешние **SDD Kit** бюджета на их собственные внутренние этапы ревью. Запуск каждого **Track Worker** как независимого процесса Depth 0 в его **Track Slot** полностью изолирует состояние Git, переменные окружения (включая выделенный `PORT`) и хуки **Scope Guard**.

- **См.:** [`ARCHITECTURE.md` §4.12 — Подсистема Depth-0 `WaveRunner` и `TrackExecutionPolicy`](ARCHITECTURE.md#412-подсистема-depth-0-waverunner-и-trackexecutionpolicy-srcsdd_parallelrunnerpy) · **Code:** `AutopilotLauncher`, `WaveRunner`, `compute_track_port`

---

## 3. Барьерное слияние, восстановление и откат

### Q9. Что проверяется на **Barrier Checkpoint** до слияния любой **Track Branch** в главную ветку?

До начала интеграции **Barrier Checkpoint** проверяет каждую **Track Branch** изолированно. Он сверяет `git status` и `git diff` с **LockManifest** каждого слота, обрабатывает накопленные запросы **Scope Escalation** и запускает **Pre-Merge AST Diff Gate** по диффам параллельных веток для перехвата виртуальных циклов импортов (Класс G), дрейфа сигнатур и констант (Классы A/B), дублирования новых хелперов через AST-шинглы (Класс F) и коллизий манифестов зависимостей (Класс H). Проблемные треки отклоняются с формированием **Barrier Feedback**, не попадая в главную ветку.

- **См.:** [`ARCHITECTURE.md` §4.8 — `Pre-Merge AST Diff Gate`, `Checkpoint Quality Gate` и `Partial Barrier Merge`](ARCHITECTURE.md#48-pre-merge-ast-diff-gate-checkpoint-quality-gate-и-partial-barrier-merge) · **Code:** `WorktreeManager.verify_wave`, `run_pre_merge_ast_diff_gate`, `ASTGateFinding`

### Q10. Почему **Monotonic Status Merger** гарантирует отсутствие конфликтов в файлах **Status Tracker** независимо от порядка веток?

Параллельные **Track Worker** или барьерные обновления часто затрагивают соседние строки в общих файлах **Status Tracker** (YAML, Markdown-чеклисты или JSONL). **Monotonic Status Merger** задаёт линейный порядок прогресса **TaskStatus** (`backlog`/`blocked`/`escalated-deferred` < `ready-for-dev` < `in-progress` < `review` < `done`) и сводит каждую запись операцией $\max(\text{rank})$ между базой и сливаемыми ветками. Поскольку `max` коммутативна, ассоциативна и идемпотентна, итоговый **Status Tracker** всегда одинаков вне зависимости от порядка вливания веток и не содержит конфликтных маркеров.

- **См.:** [`ARCHITECTURE.md` §4.4 — Полиморфный `Monotonic Status Merger`](ARCHITECTURE.md#44-полиморфный-monotonic-status-merger) · **Code:** `TaskStatus.rank`, `get_status_merger`, `merge_sprint_status_yaml`, `merge_markdown_task_checklists`

### Q11. Зачем нужен **AST Registry Merger** для **Additive Registry**, а не обычный текстовый мердж Git или `merge=union`?

Слепое включение `merge=union` в `.gitattributes` ломает синтаксис Python, когда две ветки правят многострочные импорты, кортежи `__all__` или декораторы в конце файла. **AST Registry Merger** без внешних зависимостей разбирает трёхсторонний Python AST (`base`, `ours`, `theirs`) и сливает верхние импорты (удерживая `from __future__` наверху и перенося строки длиннее 88 символов), экспорты `__all__` и ортогональные определения верхнего уровня до блока `if __name__ == "__main__":`. При двусторонней правке существующей функции или коллизии имён он срабатывает по принципу fail-closed (`None`) и передаёт ветку в **Partial Barrier Merge**.

- **См.:** [`ARCHITECTURE.md` §4.8 — `Pre-Merge AST Diff Gate`, `Checkpoint Quality Gate` и `Partial Barrier Merge`](ARCHITECTURE.md#48-pre-merge-ast-diff-gate-checkpoint-quality-gate-и-partial-barrier-merge) · **Code:** `merge_python_additive_registry`, `is_python_registry_candidate`

### Q12. Как **Partial Barrier Merge** и **Culprit Isolation** восстанавливают интеграцию при падении общего **Checkpoint Quality Gate**?

Когда один **WaveTrack** вызывает конфликт или ломает общий **Checkpoint Quality Gate** (`pytest`, `mypy`, `ruff`), полный откат всей **Wave** уничтожил бы полезную работу остальных треков. В режиме **Partial Barrier Merge** ядро запускает **Culprit Isolation** (`_isolate_culprit_tracks_sequentially`): возвращает ветку к добарьерному состоянию и последовательно повторно применяет каждую кандидатную **Track Branch** поверх принятого здорового префикса с прогоном гейтов после каждого шага. Здоровые ветки фиксируются в главной ветке, а каждый сбойный **WaveTrack** сохраняется в **Safety Backup Branch**, получает **Barrier Feedback** и перепланируется в следующую **Wave**.

- **См.:** [`ARCHITECTURE.md` §4.8 — `Pre-Merge AST Diff Gate`, `Checkpoint Quality Gate` и `Partial Barrier Merge`](ARCHITECTURE.md#48-pre-merge-ast-diff-gate-checkpoint-quality-gate-и-partial-barrier-merge) · **Code:** `PartialMergeOutcome`, `WorktreeManager.merge_wave`, `WorktreeManager._isolate_culprit_tracks_sequentially`

### Q13. В чём разница между **Wave Abort** и **LIFO Wave Rollback** и как защищён код **Track Worker**?

**Wave Abort** отменяет *ещё не слитую* активную **Wave**, сбрасывая рабочие копии всех **Track Slot** и их ветки к текущему `HEAD` главной ветки, не затрагивая саму главную ветку и историю ранее завершённых **Wave**. **LIFO Wave Rollback** откатывает последнюю *уже слитую* **Wave** строго в порядке Last-In-First-Out (`LIFORollbackViolationError` блокирует нарушение порядка истории), возвращая главную ветку к добарьерному коммиту и восстанавливая **TaskStatus** через **Kit Adapter**. И **LIFO Wave Rollback**, и отклонение трека в **Partial Barrier Merge** предварительно создают **Safety Backup Branch**, чтобы коммиты воркеров не были потеряны.

- **См.:** [`ARCHITECTURE.md` §4.7 — Движок `Wave Abort` и `LIFO Wave Rollback`](ARCHITECTURE.md#47-движок-wave-abort-и-lifo-wave-rollback) · **Code:** `WorktreeRollbackManager.abort_wave`, `WorktreeRollbackManager.rollback_wave`, `LIFORollbackViolationError`, `WorktreeManager._preserve_failed_track_branch`

---

## 4. Границы ядра и внешние контракты

### Q14. Почему ядро `sdd-parallel` работает без вызовов LLM и не считает стоимость токенов внутри планировщика?

Встраивание вызовов LLM, тарифных сеток провайдеров или сетевых клиентов телеметрии в планировщик сделало бы расписание недетерминированным, медленным и зависимым от внешних API. Ядро остаётся строго детерминированным и автономным: оно строит **WavePlan** из статических спецификаций, AST-структуры и опционального `code-review-graph` с нулём обращений к LLM. Маршрутизация моделей и наблюдаемость затрат вынесены во внешние системы за пределы ядра через узкие JSON-контракты.

- **См.:** [`ARCHITECTURE.md` §4.11 — Узкие внешние порты, `TaskStructuralSignals` и `Run Manifest`](ARCHITECTURE.md#411-узкие-внешние-порты-taskstructuralsignals-и-run-manifest-adr-0009) · **Code:** `BSPWaveScheduler.schedule`, `TaskStructuralSignals`, `WaveRunManifest`

### Q15. Как **SDDAdapterProtocol** поддерживает несколько **SDD Kit** и что происходит при наличии двух активных китов в одном репозитории?

Ядро никогда не парсит форматы отдельных китов напрямую — вместо этого каждый **Kit Adapter** реализует единый **SDDAdapterProtocol**, извлекая канонические **TaskNode**, отдавая пути **Status Tracker** и **Protected Contract**, а также синхронизируя обновления и сброс **TaskStatus**. При `--kit auto`, обнаружив несколько **SDD Kit** в одном репозитории, ядро проверяет число незавершённых **TaskNode**: если активные задачи есть только в одном ките, выбирается он, а файлы неактивных китов блокируются как **Protected Contract**; если незавершённые задачи присутствуют сразу в двух и более китах, ядро срабатывает по принципу fail-closed с ошибкой `AmbiguousMultiKitError`.

- **См.:** [`ARCHITECTURE.md` §1.3 — Сосуществование китов и Fail-Closed Ambiguity Guard](ARCHITECTURE.md#13-сосуществование-китов-и-fail-closed-ambiguity-guard) · **Code:** `SDDAdapterProtocol`, `ADAPTER_REGISTRY`, `get_adapter`, `AmbiguousMultiKitError`

### Q16. Как связаны **TaskStructuralSignals**, **Routing Override**, **EffortTier**, **Bounded Cyclic Review** и **Run Manifest**?

На этапе планирования ядро рассчитывает статические метрики сложности каждого **TaskNode** в **TaskStructuralSignals** (`files_count`, `max_fan_in`, `touches_spine`, `ast_loc`, `conflict_degree`) и экспортирует их в **WavePlan**. Внешний маршрутизатор передаёт внутрь по-задачные **Routing Override** (модель, глубина рассуждений, режим исполнения), перекрывающие грубую подсказку **EffortTier** при запуске **Track Worker**, а **Bounded Cyclic Review** обеспечивает строгий бюджет итераций (`SingleShotExecutionPolicy` или `BoundedCyclicReviewPolicy` с заморозкой при сходимости и гашением осцилляций). На **Barrier Checkpoint** строго *до* сброса **Track Slot** функция `harvest_wave_manifest()` записывает **Run Manifest** с хэшами коммитов, предотвращёнными конфликтами и ID сессий для внешней наблюдаемости.

- **См.:** [`ARCHITECTURE.md` §4.11 — Узкие внешние порты, `TaskStructuralSignals` и `Run Manifest`](ARCHITECTURE.md#411-узкие-внешние-порты-taskstructuralsignals-и-run-manifest-adr-0009) · **Code:** `TaskStructuralSignals`, `RoutingOverride`, `EffortTier`, `BoundedCyclicReviewPolicy`, `harvest_wave_manifest`
