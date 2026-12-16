# 📖 SDD-Parallel — Glosario del dominio (Lenguaje ubicuo)

<p align="center">
  <b>🌐 Idioma:</b>
  <a href="../../../GLOSSARY.md">English</a> |
  <a href="../zh-CN/GLOSSARY.md">简体中文</a> |
  <b>Español</b> |
  <a href="../pt-BR/GLOSSARY.md">Português (BR)</a> |
  <a href="../ja/GLOSSARY.md">日本語</a> |
  <a href="../ko/GLOSSARY.md">한국어</a> |
  <a href="../ru/GLOSSARY.md">Русский</a>
</p>

Planificador determinista de oleadas en paralelo, aprovisionador de espacios de trabajo aislados y compuerta de fusión por barrera para el Desarrollo Basado en Especificaciones (SDD). El núcleo de `sdd-parallel` (en adelante, *el núcleo*) opera sin llamadas a modelos de lenguaje y traduce los artefactos de especificaciones externas en planificaciones paralelas libres de conflictos y protegidas contra colisiones semánticas de segundo orden.

---

## Lenguaje del dominio

### 1. Unidades de trabajo y artefactos SDD

**SDD Kit**:
Metodología externa de especificaciones que gestiona la hoja de ruta, los contratos de diseño y los artefactos de tareas de un repositorio en su formato nativo. Cuando múltiples marcos **SDD Kit** coexisten en un mismo repositorio, el núcleo activa un único **SDD Kit** objetivo que contenga unidades **TaskNode** inacabadas y emite diagnósticos de coexistencia para los marcos restantes.
_Avoid_: backlog tool, tracker plugin, project manager

**Kit Adapter**:
Puente bidireccional para un **SDD Kit** específico que extrae unidades **TaskNode** canónicas de sus artefactos antes de la planificación y sincroniza los valores actualizados de **TaskStatus** de vuelta en su **Status Tracker** en un **Barrier Checkpoint** o durante un **LIFO Wave Rollback**.
_Avoid_: parser, connector, loader

**Epic**:
Grupo nombrado de unidades **TaskNode** relacionadas dentro de un **SDD Kit** (como una iniciativa, funcionalidad o fase) que delimita el alcance de sus identificadores y puede requerir un **Protected Contract** compartido antes de que pueda iniciar una **Wave**.
_Avoid_: feature folder, milestone, initiative

**TaskNode**:
La única unidad de trabajo canónica dentro del núcleo, extraída de un **SDD Kit** y definida por su **TaskStatus**, **Write Surface**, **Read Surface** y dependencias respecto a otras unidades **TaskNode**.
_Avoid_: story, ticket, issue, work item (úsalos solo al citar artefactos externos sin procesar de un **SDD Kit**)

**TaskStatus**:
La posición de un **TaskNode** en un semiretículo monótono de progreso: al ser fusionado por **Monotonic Status Merger**, el estado avanza únicamente hacia adelante rumbo a la finalización, mientras que el retroceso ocurre exclusivamente ante una **Scope Escalation**, un rechazo durante **Partial Barrier Merge** o un **LIFO Wave Rollback**.
_Avoid_: state, stage, triage label

**Write Surface**:
El conjunto de archivos del repositorio previstos para su creación o modificación al ejecutar un **TaskNode**.
_Avoid_: target files, touched files, write_files

**Read Surface**:
El conjunto de archivos del repositorio cuya lectura o importación es necesaria al ejecutar un **TaskNode**, sin permiso para modificarlos.
_Avoid_: context files, read_files

**Status Tracker**:
Artefacto compartido perteneciente a un **SDD Kit** externo que registra el **TaskStatus** actual de cada **TaskNode**; es actualizado por procesos **Track Worker** paralelos durante una **Wave** (reconciliado por **Monotonic Status Merger**) o de forma centralizada mediante el **Kit Adapter** en un **Barrier Checkpoint**.
_Avoid_: status file, progress log, backlog file

**Protected Contract**:
Artefacto compartido de planificación, arquitectura o configuración perteneciente a un **SDD Kit** externo (como una constitución, contexto de **Epic**, configuración global o registro estructural inmutable de **TaskNode**) que se actualiza únicamente en la rama principal fuera de la ejecución paralela (durante **Wave 0** o entre pasos de **Wave**) y permanece bloqueado en modo solo lectura para cada **Track Worker** durante toda una **Wave**.
_Avoid_: locked spec, static doc, forbidden_files

### 2. Taxonomía de archivos y grafo de conflictos

**FileRole**:
La clasificación arquitectónica de un archivo del repositorio —**Spine File**, **Additive Registry** o **Standard Module**— que rige cómo múltiples unidades **TaskNode** pueden referenciarlo simultáneamente en su **Write Surface**.
_Avoid_: file type, module category

**Spine File**:
Esquema de datos fundacional, contrato o módulo central de alta centralidad cuya inclusión en la **Write Surface** de múltiples unidades **TaskNode** exige una serialización secuencial estricta entre distintos pasos de **Wave**.
_Avoid_: core file, shared file, bottleneck

**Spine Bucket**:
Directorio ordenado de artefactos secuenciales (como migraciones de esquema o registros de decisiones de arquitectura) dentro del cual la presencia de archivos nuevos, incluso *con nombres distintos*, en la **Write Surface** de múltiples unidades **TaskNode** se serializa en pasos de **Wave** distintos para evitar colisiones de numeración.
_Avoid_: migration folder, locked directory

**Additive Registry**:
Módulo de punto de entrada que puede aparecer simultáneamente en la **Write Surface** de múltiples unidades **TaskNode** dentro de la misma **Wave** para registros independientes de comandos o exportaciones de símbolos, reconciliado de forma determinista en la barrera por **AST Registry Merger**.
_Avoid_: shared router, union file

**Standard Module**:
Módulo regular de lógica de negocio, presentación o pruebas donde cualquier superposición de **Write Surface** entre dos unidades **TaskNode** prohíbe ejecutarlas en la misma **Wave**, salvo que se demuestre estáticamente **Intra-File Function Isolation**.
_Avoid_: regular file, leaf file

**Intra-File Function Isolation**:
Condición verificada estáticamente que demuestra que los cambios en la **Write Surface** de dos unidades **TaskNode** apuntan a funciones existentes distintas dentro del mismo **Standard Module**, con cero dependencias de llamada directas o transitivas dentro del archivo entre ellas.
_Avoid_: line-level scope, function lock

**Symbol Linking**:
Resolución estática de nombres de clases, funciones/métodos y constantes en mayúsculas filtradas mencionados en la especificación de un **TaskNode** hacia rutas de archivos del repositorio, con poda de ambigüedad; opera estrictamente en modo Impact-Only, añade las rutas únicamente a **Impact Radius**, nunca modifica **Write Surface** y emite sugerencias de rutas que no son **Spine File** cuando la **Write Surface** está vacía (validado por **Wave** antes de aprovisionar el **Track Slot**).
_Avoid_: fuzzy matching, text search

**Impact Radius**:
La vecindad en el grafo de llamadas e importaciones que rodea la **Write Surface** de un **TaskNode**, abarcando todos los módulos aguas abajo que pueden verse afectados semánticamente por cambios en esos archivos.
_Avoid_: blast radius, dependency tree

**Namespace Token**:
Identificador global de interfaz externa —como una opción de línea de comandos, variable de entorno o ruta HTTP— reclamado en la especificación de un **TaskNode**; las entradas de **Namespace Token** coincidentes entre dos tareas disparan una **Type-2 Collision** y una arista **ConflictEdge** bloqueante incluso cuando sus conjuntos **Write Surface** no se intersecan.
_Avoid_: global key, symbol name

**Type-1 Collision**:
Intersección directa de **Write Surface** entre dos unidades **TaskNode** fuera de archivos **Additive Registry** y de **Intra-File Function Isolation**, que produciría marcadores de conflicto textual de fusión si se ejecutaran simultáneamente.
_Avoid_: git conflict, file overlap

**Type-2 Collision**:
Conflicto semántico de segundo orden —también llamado *bomba de fusión semántica*— en el que los commits de ramas **Track Branch** paralelas se fusionan limpiamente con cero marcadores de conflicto textual pero rompen la compilación, los tipos, los invariantes en tiempo de ejecución o la arquitectura del sistema. Se divide en ocho clases mutuamente excluyentes: (A) *Ruptura de firmas y tipos*, (B) *Deriva de comportamiento y valores por defecto*, (C) *Colisión de secuencia en* **Spine Bucket**, (D) *Colisión de* **Namespace Token**, (E) *Contención de recursos compartidos y ciclo de vida*, (F) *Duplicación semántica de utilidades*, (G) *Importación circular entre ramas* y (H) *Deriva de manifiestos de dependencias y archivos de bloqueo*.
_Avoid_: silent bug, logical conflict

**ConflictEdge**:
Arista de restricción entre dos unidades **TaskNode** en el grafo de conflictos del núcleo que prohíbe ubicarlas en la misma **Wave**. Puede ser una *arista de ordenamiento dirigida* (originada por dependencias explícitas o por un **Spine File** o **Spine Bucket** compartido, exigiendo un orden secuencial estricto entre pasos **Wave**) o una *arista de incompatibilidad no dirigida* (originada por una **Type-1 Collision** o una **Type-2 Collision**, prohibiendo únicamente la ejecución dentro de la misma **Wave**).
_Avoid_: dependency link, blocker

### 3. Planificación de oleadas y aislamiento de ranuras

**Wave 0**:
La fase de preparación previa en la rama principal del repositorio antes de la primera **Wave** paralela, durante la cual se limpian los cambios sin confirmar, se finalizan los artefactos **Protected Contract** requeridos para los grupos **Epic** objetivo y se extraen utilidades fundacionales compartidas.
_Avoid_: pre-flight step, setup phase

**WavePlan**:
La planificación completa, determinista y acíclica del repositorio construida por el núcleo, que asigna el 100 % de las unidades **TaskNode** inacabadas del **SDD Kit** activo en pasos **Wave** ordenados de acuerdo con su grafo **ConflictEdge**.
_Avoid_: roadmap, schedule file

**Wave**:
Un único paso de ejecución Bulk Synchronous Parallel que contiene un conjunto de asignaciones **WaveTrack** mutuamente libres de conflictos que se ejecutan simultáneamente hasta un **Barrier Checkpoint** compartido.
_Avoid_: batch, sprint, phase, stage

**WaveTrack**:
La asignación lógica de una o más unidades **TaskNode** secuenciales a un **Track Slot** específico durante la vigencia de una única **Wave**.
_Avoid_: slot, worktree, thread, lane

**Track Slot**:
Directorio físico permanente de copia de trabajo en disco que comparte dependencias pesadas del entorno con el repositorio principal y se reutiliza entre transiciones de **Wave** mediante un reinicio atómico in situ sin eliminar el directorio.
_Avoid_: ephemeral worktree, track, container

**Track Branch**:
La rama aislada de control de versiones vinculada a un **Track Slot** durante la vigencia de la **Wave** activa e integrada en la rama principal en el **Barrier Checkpoint**.
_Avoid_: feature branch, task branch

**Track Worker**:
Proceso de agente de nivel superior aislado que se ejecuta directamente dentro del directorio de trabajo de un **Track Slot** para completar su **WaveTrack** asignado bajo la guía de **Track Context** y el perímetro de **LockManifest**.
_Avoid_: subagent, background thread, worker agent

**Track Context**:
El informe operativo legible por humanos y agentes aprovisionado dentro de un **Track Slot** antes de la ejecución, que informa al **Track Worker** sobre su **WaveTrack** asignado (y unidades **TaskNode**), su **Write Surface** exclusiva, las reglas de **Additive Registry** de solo anexión, los archivos bloqueados de carriles hermanos y cualquier **Barrier Feedback** previo.
_Avoid_: worker prompt, context dump

**LockManifest**:
El perímetro de seguridad legible por máquina dentro de un **Track Slot** aplicado por **Scope Guard**, que define los patrones de escritura permitidos, las rutas **Additive Registry** compartidas, los archivos prohibidos propiedad de asignaciones **WaveTrack** hermanas o de reglas **Protected Contract**, y los recursos de ejecución aislados tales como un puerto de red dedicado.
_Avoid_: permission file, acl config, blast radius

**Scope Guard**:
El mecanismo de cumplimiento en tres niveles dentro de un **Track Slot** que intercepta las operaciones de archivo, los comandos de terminal y los permisos de escritura en el sistema de archivos del **Track Worker** para bloquear cualquier mutación fuera de **LockManifest**, manteniendo limpio el estado del control de versiones.
_Avoid_: sandbox, linter, firewall

**Scope Escalation**:
El protocolo estructurado en tiempo de ejecución que se activa cuando un **Track Worker** encuentra un archivo prohibido por **LockManifest**: durante la **Wave**, el **Track Worker** detiene la mutación y registra una solicitud de expansión, y en el **Barrier Checkpoint** el núcleo anexa el archivo solicitado a la **Write Surface** del **TaskNode** y difiere la tarea a una **Wave** posterior replanificando el resto del **WavePlan**.
_Avoid_: lock violation, barrier NACK, permission error

### 4. Fusión en barrera y recuperación

**Barrier Checkpoint**:
La compuerta de sincronización al final de una **Wave** donde cada **Track Branch** pasa por una auditoría de cumplimiento de **LockManifest**, análisis de **Pre-Merge AST Diff Gate** y verificación de **Checkpoint Quality Gate** antes de integrarse en la rama principal y avanzar a la siguiente **Wave**.
_Avoid_: sync point, release gate, merge step

**Pre-Merge AST Diff Gate**:
El analizador estático previo a la barrera que inspecciona las diferencias entre las cabeceras paralelas de **Track Branch** *antes* de fusionarlas en la rama principal para detectar defectos estructurales de **Type-2 Collision**: importaciones circulares entre ramas, deriva de firmas o valores por defecto, funciones auxiliares nuevas duplicadas y colisiones en archivos de bloqueo de dependencias.
_Avoid_: linter, pre-commit hook

**Checkpoint Quality Gate**:
Comprobación de verificación de proyecto agnóstica a la pila tecnológica —como conjuntos de pruebas automatizadas, comprobación estática de tipos o linting— ejecutada en un **Barrier Checkpoint** para confirmar que la rama principal integrada sigue sana.
_Avoid_: ci script, smoke test

**Monotonic Status Merger**:
El reconciliador determinista a tres vías para artefactos **Status Tracker** que selecciona el rango de **TaskStatus** más alto entre la rama base y las ramas que se fusionan, garantizando una integración de estados libre de conflictos.
_Avoid_: yaml resolver, git union merge

**AST Registry Merger**:
El fusionador determinista de árbol sintáctico a tres vías para archivos **Additive Registry** que combina de forma segura importaciones, exportaciones y nuevas definiciones de nivel superior disjuntas, fallando de forma segura en modo **Partial Barrier Merge** si se mutan cuerpos de funciones existentes o símbolos en colisión.
_Avoid_: text merger, regex merger

**Partial Barrier Merge**:
Modo de integración en barrera en el cual los commits sanos de **Track Branch** aterrizan de forma incremental en la rama principal mientras las asignaciones **WaveTrack** que fallan se aíslan y se posponen sin descartar el trabajo sano de los carriles hermanos.
_Avoid_: best-effort merge, cherry-pick

**Culprit Isolation**:
El procedimiento determinista de aislamiento en un **Barrier Checkpoint** que señala con exactitud qué **WaveTrack** específico rompió un **Checkpoint Quality Gate** combinado reproduciendo secuencialmente las fusiones candidatas de **Track Branch** sobre el prefijo sano aceptado.
_Avoid_: culprit bisection, git bisect, random retry

**Barrier Feedback**:
La carga útil de diagnóstico estructurada emitida por el núcleo cuando un **WaveTrack** falla un **Barrier Checkpoint** (en la fusión, en **Pre-Merge AST Diff Gate** o en **Checkpoint Quality Gate**), capturando la etapa del fallo, la salida de error y la referencia a su **Safety Backup Branch** para inyectarlos en el **Track Context** de la siguiente **Wave**.
_Avoid_: barrier NACK, error log, scope escalation, crash report

**Safety Backup Branch**:
Rama de respaldo inmutable en el control de versiones creada automáticamente antes de rechazar un **WaveTrack** fallido ante un fallo de **Pre-Merge AST Diff Gate** o durante **Partial Barrier Merge**, o antes de ejecutar un **LIFO Wave Rollback**, garantizando que ningún código de un **Track Worker** se pierda nunca de forma permanente.
_Avoid_: temp branch, stash, backup ref

**Wave Abort**:
La cancelación de una **Wave** activa *no fusionada*, reiniciando todas las copias de trabajo **Track Slot** a la cabecera actual de la rama principal sin alterar la rama principal ni el historial de **Wave** completadas previamente.
_Avoid_: wave rollback, git reset

**LIFO Wave Rollback**:
La reversión transaccional de la **Wave** *fusionada* más recientemente en estricto orden Último en Entrar, Primero en Salir, preservando una **Safety Backup Branch**, revirtiendo la rama principal a su commit previo a la barrera y restaurando el **TaskStatus** de las unidades **TaskNode** afectadas mediante el **Kit Adapter**.
_Avoid_: git revert, wave abort

### 5. Políticas de ejecución y contratos externos

**EffortTier**:
Indicación gruesa por defecto de complejidad cognitiva (baja, media o alta) asignada a un **TaskNode** como respaldo cuando no se proporciona ningún **Routing Override** externo.
_Avoid_: model tier, cost tier

**TaskStructuralSignals**:
Vector determinista de métricas estáticas de complejidad calculado para cada **TaskNode** (que abarca el tamaño de la **Write Surface**, centralidad del módulo, implicación de **Spine File**, volumen de código y grado de **ConflictEdge**) y exportado en el **WavePlan** para sistemas externos de enrutamiento.
_Avoid_: token estimate, cost score

**Routing Override**:
Contrato de entrada externo que suministra por cada **TaskNode** anulaciones de selección de modelo, esfuerzo de razonamiento y modo de ejecución —redactado por un sistema de enrutamiento externo o por un operador— que prevalece sobre el **EffortTier** por defecto al lanzar un **Track Worker**.
_Avoid_: internal router config, model map

**TaskIntentVector**:
*(Planificado)* Pasaporte estructurado de intención semántica extraído de la especificación de un **TaskNode** antes de escribir código alguno, capturando nuevas utilidades propuestas, invariantes de comportamiento mutados, entradas **Namespace Token** reclamadas y recursos de ejecución compartidos.
_Avoid_: embedding, prompt summary

**Intent Collision Classifier**:
*(Planificado)* Clasificador opcional por pares que compara pasaportes **TaskIntentVector** de pares de **TaskNode** disjuntos en archivos durante la construcción del **WavePlan** para inyectar restricciones **ConflictEdge** preventivas frente a riesgos latentes de **Type-2 Collision**.
_Avoid_: llm planner, duplicate checker

**Bounded Cyclic Review**:
Política de ejecución autónoma de un **WaveTrack** en la que un **Track Worker** y un revisor independiente iteran dentro de un presupuesto estricto de ciclos, congelando el código ante un veredicto calificado y amortiguando las oscilaciones repetitivas de corregir y romper.
_Avoid_: infinite agent loop, parent polling

**Run Manifest**:
El libro mayor estructurado de hechos de ejecución registrado en un **Barrier Checkpoint** estrictamente antes del reinicio del **Track Slot**, capturando hashes de commits, archivos modificados, restricciones **ConflictEdge** prevenidas e identificadores de sesión de **Track Worker** para auditoría y sistemas externos de observabilidad.
_Avoid_: telemetry log, trace dump

---

## Relaciones

- Un repositorio puede contener artefactos de múltiples marcos **SDD Kit**; el núcleo activa un **SDD Kit** y emite diagnósticos de coexistencia para cualquier directorio **SDD Kit** inactivo.
- Un **SDD Kit** está conectado mediante exactamente un **Kit Adapter**, que traduce sus artefactos en unidades **TaskNode** agrupadas por **Epic**, identifica sus archivos **Status Tracker** y protege sus archivos **Protected Contract**.
- Cada **TaskNode** declara un **TaskStatus**, una **Write Surface**, una **Read Surface** y **TaskStructuralSignals**; **Symbol Linking** puebla únicamente su **Impact Radius** (sin modificar nunca **Write Surface**) y emite sugerencias cuando la **Write Surface** está vacía, con validación por **Wave** antes de aprovisionar el **Track Slot**.
- Cada archivo del repositorio recibe un **FileRole** (**Spine File**, **Additive Registry** o **Standard Module**), y los directorios secuenciales ordenados se agrupan como un **Spine Bucket**.
- Los conjuntos **Write Surface** superpuestos producen una **Type-1 Collision** salvo que queden aislados por **Additive Registry** o **Intra-File Function Isolation**; las interacciones semánticas a través de **Impact Radius**, **Spine Bucket**, **Namespace Token** o **TaskIntentVector** producen una **Type-2 Collision**.
- Cada dependencia, **Type-1 Collision** y **Type-2 Collision** previa al plan (incluidas las predichas por un **Intent Collision Classifier**) se convierte en una **ConflictEdge** en el **WavePlan**.
- Un **WavePlan** particiona el 100 % de las unidades **TaskNode** inacabadas en pasos **Wave** ordenados precedidos por **Wave 0**.
- Cada **Wave** contiene asignaciones **WaveTrack** mutuamente libres de conflictos, y cada **WaveTrack** se vincula a un **Track Slot** permanente, una **Track Branch**, un **Track Worker**, un **Track Context** y un **LockManifest** aplicado por **Scope Guard**.
- Una **Scope Escalation** registrada durante una **Wave** se resuelve en el **Barrier Checkpoint**, ampliando la **Write Surface** del **TaskNode** y replanificándolo en una **Wave** posterior; un **Barrier Checkpoint** fallido aísla al culpable mediante **Partial Barrier Merge** y **Culprit Isolation**, preserva su trabajo en una **Safety Backup Branch** y pasa **Barrier Feedback** al **Track Context** de la siguiente **Wave**.
- Una **Wave** termina en un **Barrier Checkpoint** que ejecuta **Pre-Merge AST Diff Gate**, **Monotonic Status Merger**, **AST Registry Merger** y **Checkpoint Quality Gate**, y luego registra un **Run Manifest** antes de reiniciar los directorios **Track Slot**.
- Antes de que un **Barrier Checkpoint** fusione, una **Wave** se cancela mediante **Wave Abort**; tras la integración en la rama principal, la **Wave** más reciente se revierte mediante **LIFO Wave Rollback**.
- **TaskStructuralSignals** fluye hacia afuera hacia sistemas externos de enrutamiento, **Routing Override** fluye hacia adentro para reemplazar **EffortTier** en los lanzamientos de **Track Worker**, y **Run Manifest** fluye hacia afuera hacia sistemas externos de observabilidad.

---

## Diálogo de ejemplo

### 1. Ingesta multi-kit, contratos y enlace de símbolos

> **Desarrollador:** "Este repositorio aún tiene artefactos antiguos de un **SDD Kit**, mientras que la hoja de ruta activa vive en otro **SDD Kit**. Y las nuevas descripciones de **TaskNode** no listan rutas de archivos, solo nombres de clases."
> **Experto del dominio:** "El núcleo detecta ambos, activa únicamente el **SDD Kit** con unidades **TaskNode** inacabadas y advierte sobre la coexistencia. Su **Kit Adapter** carga las tareas y **Symbol Linking** coloca esas rutas únicamente en **Impact Radius**, emitiendo sugerencias para la **Write Surface** vacía antes de aprovisionar el **Track Slot**."
>
> **Desarrollador:** "Espera... ¿qué pasa si un **TaskNode** ya tiene una **Write Surface** explícita y su texto también menciona una clase del modelo de datos central proveniente de un **Spine File**?"
> **Experto del dominio:** "Como **Symbol Linking** nunca modifica **Write Surface**, ese **Spine File** referenciado indirectamente va estrictamente a **Impact Radius** en lugar de **Write Surface**, evitando un **ConflictEdge** falso. Y recuerda: mientras el **Status Tracker** se reconcilia por cada **SDD Kit**, el **Protected Contract** del **Epic** permanece bloqueado en modo solo lectura durante toda la **Wave**."

### 2. Planificación de colisiones sin superposición de archivos

> **Desarrollador:** "¿Por qué dos unidades **TaskNode** con el mismo **Additive Registry** en su **Write Surface** cayeron en la misma **Wave**, mientras que dos tareas que crean archivos completamente diferentes en la carpeta de migraciones quedaron separadas?"
> **Experto del dominio:** "El **Additive Registry** permite anexiones en paralelo porque **AST Registry Merger** las reconcilia de forma determinista en la barrera. La carpeta de migraciones es un **Spine Bucket**: crear dos archivos simultáneamente ahí provoca una **Type-2 Collision** sobre los números de secuencia, así que el núcleo añade una **ConflictEdge** dirigida."
>
> **Desarrollador:** "¿Y qué ocurre con dos tareas que apuntan a archivos **Standard Module** totalmente separados que ni siquiera se importan entre sí?"
> **Experto del dominio:** "Se ejecutan en paralelo salvo que reclamen el mismo **Namespace Token** —como la misma opción de línea de comandos o ruta—, lo cual añade una **ConflictEdge** no dirigida. En cambio, si dos tareas comparten un **Standard Module**, deben demostrar **Intra-File Function Isolation** o separarse entre oleadas."

### 3. Aislamiento de ranuras y escalado dinámico de alcance

> **Desarrollador:** "Terminamos **Wave 0** y lanzamos tres procesos **Track Worker** en sus directorios **Track Slot**. A mitad de camino, un trabajador se da cuenta de que tiene que editar un archivo de utilidades bloqueado por un **WaveTrack** hermano."
> **Experto del dominio:** "**Scope Guard** bloquea la escritura de inmediato basándose en **LockManifest**. En lugar de forzar un conflicto, el **Track Worker** dispara una **Scope Escalation** y deja de mutar ese archivo."
>
> **Desarrollador:** "¿Eso arruina el resto de la **Wave**?"
> **Experto del dominio:** "En absoluto. En el **Barrier Checkpoint**, los carriles hermanos sanos se fusionan normalmente. El núcleo añade ese archivo de utilidades a la **Write Surface** del **TaskNode** escalado y lo replanifica automáticamente en la siguiente **Wave** del **WavePlan**."

### 4. Fusión parcial en barrera, recuperación y reversión

> **Desarrollador:** "En el **Barrier Checkpoint**, **Pre-Merge AST Diff Gate** pasó y **Monotonic Status Merger** reconcilió el **Status Tracker**, pero el **Checkpoint Quality Gate** combinado falló. ¿Perdemos los tres carriles?"
> **Experto del dominio:** "No; eso es precisamente lo que evita **Partial Barrier Merge**. **Culprit Isolation** reproduce secuencialmente cada **Track Branch** sobre el prefijo sano aceptado, aterriza las ramas sanas y aísla el **WaveTrack** fallido."
>
> **Desarrollador:** "¿Qué pasa con el código que el **Track Worker** fallido ya escribió?"
> **Experto del dominio:** "Antes de reiniciar el **Track Slot**, el núcleo preserva sus commits en una **Safety Backup Branch**, restablece el **TaskStatus** de ese **TaskNode** y adjunta **Barrier Feedback** al **Track Context** de la siguiente **Wave**. Si en cambio hubiéramos cancelado antes de fusionar, habría sido un **Wave Abort**; si descubriéramos un fallo *después* de fusionar la oleada, ejecutaríamos un **LIFO Wave Rollback**."

### 5. Comprobaciones preventivas de intención y contratos externos de cintura estrecha

> **Desarrollador:** "¿Qué pasa si dos tareas planean escribir desde cero una nueva función auxiliar de normalización de rutas? Ninguna de las dos funciones existe todavía, así que el **Impact Radius** estático ve cero superposición."
> **Experto del dominio:** "Bajo el flujo planificado de pasaporte de intención, cada tarea recibe un **TaskIntentVector** que describe sus utilidades e invariantes propuestos. Un **Intent Collision Classifier** opcional compara esos vectores e inserta una **ConflictEdge** preventiva —o empuja la utilidad compartida a **Wave 0**— antes de que arranque cualquier **Track Worker**."
>
> **Desarrollador:** "¿Y dónde viven las comparativas de modelos, la selección del esfuerzo de razonamiento y la analítica de costo de tokens?"
> **Experto del dominio:** "Fuera de este núcleo. Exportamos **TaskStructuralSignals** en el **WavePlan**, aceptamos decisiones de modelo por tarea hacia adentro mediante un **Routing Override** (recurriendo a **EffortTier** solo cuando se omite) y emitimos un **Run Manifest** en la barrera para herramientas externas de observabilidad."

---

## Ambigüedades señaladas

- **Confusión entre "Track" / "Worktree" (resuelta):** Antes se usaban indistintamente para tres conceptos diferentes. Resuelto: **WaveTrack** es la asignación lógica dentro de la planificación de una **Wave**; **Track Slot** es el directorio físico permanente de copia de trabajo en disco; **Track Branch** es la rama temporal de control de versiones activa durante esa **Wave**.
- **"Story" / "Ticket" / "Issue" frente a `TaskNode` (resuelta):** Los marcos **SDD Kit** externos llaman stories, tickets o issues a los elementos de trabajo, y algunos manifiestos serializados conservan claves heredadas por compatibilidad. Dentro de este dominio, **TaskNode** es el único término canónico.
- **"Blast radius" frente a `Impact Radius` frente a `LockManifest` (resuelta):** Antes estaba sobrecargado tanto para la propagación del grafo de llamadas como para el cumplimiento del bloqueo de escritura. Resuelto: **Impact Radius** es la vecindad semántica de llamadas e importaciones alrededor de una **Write Surface**; **LockManifest** (aplicado por **Scope Guard**) es el perímetro de acceso de escritura dentro de un **Track Slot**.
- **`Spine File` frente a `Spine Bucket` frente a `Additive Registry` (resuelta):** Un **Spine File** serializa ediciones sobre un archivo existente de alta centralidad; un **Spine Bucket** serializa la creación de archivos nuevos *distintos* dentro de un directorio numerado secuencialmente; un **Additive Registry** permite anexiones concurrentes en la misma **Wave**, reconciliadas por **AST Registry Merger**.
- **`Type-2 Collision` frente a arista semántica del grafo de llamadas (resuelta):** La superposición del **Impact Radius** del grafo de llamadas es solo un mecanismo (principalmente Clase A) dentro de la taxonomía más amplia de **Type-2 Collision** (Clases A–H), que también abarca **Spine Bucket**, **Namespace Token**, comprobaciones de **Pre-Merge AST Diff Gate** y predicciones de **Intent Collision Classifier**.
- **`Scope Escalation` frente a `Barrier Feedback` (resuelta):** Una **Scope Escalation** es iniciada *por un* **Track Worker** *durante una* **Wave** cuando es bloqueado por **LockManifest** y se resuelve en el **Barrier Checkpoint**; el **Barrier Feedback** es emitido *por el núcleo en un* **Barrier Checkpoint** cuando fallan las comprobaciones de fusión, **Pre-Merge AST Diff Gate** o **Checkpoint Quality Gate**.
- **`Wave Abort` frente a `LIFO Wave Rollback` (resuelta):** **Wave Abort** cancela una **Wave** *no fusionada* dentro de los directorios **Track Slot** sin tocar la rama principal; **LIFO Wave Rollback** revierte transaccionalmente la **Wave** *fusionada* más recientemente en la rama principal con una **Safety Backup Branch** y restablecimiento de **TaskStatus**.
- **`EffortTier` frente a `Routing Override` y sistemas externos de factoría (resuelta):** Los productos externos concretos de enrutamiento u observabilidad pertenecen a contextos delimitados separados fuera de este glosario. Este dominio posee únicamente sus puertos de cintura estrecha (**TaskStructuralSignals**, **Routing Override**, **Run Manifest**) y conserva **EffortTier** estrictamente como respaldo grueso por defecto.
