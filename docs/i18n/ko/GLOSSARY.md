# 📖 SDD-Parallel — 도메인 용어집 (Ubiquitous Language)

<p align="center">
  <b>🌐 언어:</b>
  <a href="../../../GLOSSARY.md">English</a> |
  <a href="../zh-CN/GLOSSARY.md">简体中文</a> |
  <a href="../es/GLOSSARY.md">Español</a> |
  <a href="../pt-BR/GLOSSARY.md">Português (BR)</a> |
  <a href="../ja/GLOSSARY.md">日本語</a> |
  <b>한국어</b> |
  <a href="../ru/GLOSSARY.md">Русский</a>
</p>

명세 기반 개발(Spec-Driven Development)을 위한 결정론적 병렬 웨이브 스케줄러, 격리된 워크스페이스 슬롯 프로비저너 및 배리어 병합 게이트입니다. `sdd-parallel` 코어(이하 *코어*)는 언어 모델 호출 없이 동작하며, 외부 명세 아티팩트를 2차 시맨틱 충돌로부터 보호되는 무충돌 병렬 스케줄로 변환합니다.

---

## 도메인 언어 (Language)

### 1. 작업 단위 및 SDD 아티팩트

**SDD Kit**:
고유의 형식으로 저장소의 로드맵, 설계 계약 및 작업 아티팩트를 관리하는 외부 명세 방법론입니다. 하나의 저장소에 여러 **SDD Kit** 프레임워크가 공존할 때, 코어는 미완료 **TaskNode** 단위를 포함한 하나의 대상 **SDD Kit**을 활성화하고 나머지 프레임워크에 대해서는 공존 진단을 출력합니다.
_Avoid_: backlog tool, tracker plugin, project manager

**Kit Adapter**:
특정 **SDD Kit**을 위한 양방향 브리지로서, 스케줄링 전에 해당 아티팩트에서 정규 **TaskNode** 단위를 추출하고 **Barrier Checkpoint** 시점 또는 **LIFO Wave Rollback** 중에 갱신된 **TaskStatus** 값을 해당 **Status Tracker**로 다시 동기화합니다.
_Avoid_: parser, connector, loader

**Epic**:
**SDD Kit** 내에서 관련된 **TaskNode** 단위들을 묶은 명명된 그룹(예: 이니셔티브, 기능 또는 페이즈)으로, 식별자의 범위를 한정하며 **Wave**를 시작하기 전에 공유 **Protected Contract**를 요구할 수 있습니다.
_Avoid_: feature folder, milestone, initiative

**TaskNode**:
코어 내부의 유일한 정규 작업 단위로, **SDD Kit**에서 추출되며 **TaskStatus**, **Write Surface**, **Read Surface** 및 다른 **TaskNode** 단위에 대한 의존성으로 정의됩니다.
_Avoid_: story, ticket, issue, work item (원시 외부 **SDD Kit** 아티팩트를 인용할 때만 사용)

**TaskStatus**:
단조 진행 반격자(monotonic progress semi-lattice) 상에서 **TaskNode**가 가지는 위치입니다. **Monotonic Status Merger**로 병합할 때 상태는 완료 방향으로만 전진하며, 역방향 초기화는 오직 **Scope Escalation**, **Partial Barrier Merge** 중의 거부 또는 **LIFO Wave Rollback** 시에만 발생합니다.
_Avoid_: state, stage, triage label

**Write Surface**:
**TaskNode**를 실행할 때 생성하거나 수정할 예정인 저장소 파일 집합입니다.
_Avoid_: target files, touched files, write_files

**Read Surface**:
**TaskNode**를 실행할 때 수정 권한 없이 읽거나 임포트해야 하는 저장소 파일 집합입니다.
_Avoid_: context files, read_files

**Status Tracker**:
각 **TaskNode**의 현재 **TaskStatus**를 기록하는 외부 **SDD Kit** 소유의 공유 아티팩트입니다. **Wave** 진행 중 병렬 **Track Worker** 프로세스에 의해 갱신되거나(**Monotonic Status Merger**로 조정됨) **Barrier Checkpoint**에서 **Kit Adapter**를 통해 중앙에서 갱신됩니다.
_Avoid_: status file, progress log, backlog file

**Protected Contract**:
외부 **SDD Kit**이 소유한 공유 계획, 아키텍처 또는 구성 아티팩트(예: 헌장, **Epic** 컨텍스트, 전역 설정 또는 불변 구조적 **TaskNode** 레지스트리)로, 병렬 실행 외부의 메인 브랜치에서만(**Wave 0** 중 또는 **Wave** 단계 사이) 갱신되며 **Wave**가 진행되는 동안 모든 **Track Worker**에게 읽기 전용으로 잠깁니다.
_Avoid_: locked spec, static doc, forbidden_files

### 2. 파일 분류 체계 및 충돌 그래프

**FileRole**:
여러 **TaskNode** 단위가 **Write Surface**에서 저장소 파일을 동시에 참조할 수 있는 방식을 규정하는 파일의 아키텍처 분류(**Spine File**, **Additive Registry** 또는 **Standard Module**)입니다.
_Avoid_: file type, module category

**Spine File**:
기초 데이터 스키마, 계약 또는 높은 중심성을 가진 핵심 모듈로서, 여러 **TaskNode** 단위의 **Write Surface**에 포함될 경우 서로 다른 **Wave** 단계로 엄격하게 순차 직렬화해야 합니다.
_Avoid_: core file, shared file, bottleneck

**Spine Bucket**:
순차적 아티팩트(예: 스키마 마이그레이션 또는 아키텍처 결정 기록)가 담긴 정렬된 디렉터리로, 번호 충돌을 방지하기 위해 여러 **TaskNode** 단위의 **Write Surface**에 *서로 다른 이름의* 새 파일이 포함되더라도 서로 다른 **Wave** 단계로 직렬화됩니다.
_Avoid_: migration folder, locked directory

**Additive Registry**:
동일한 **Wave** 내 여러 **TaskNode** 단위의 **Write Surface**에 동시에 등장하여 독립적인 명령 등록이나 심볼 내보내기를 수행할 수 있는 진입점 모듈이며, 배리어에서 **AST Registry Merger**에 의해 결정론적으로 조정됩니다.
_Avoid_: shared router, union file

**Standard Module**:
일반적인 비즈니스 로직, 프레젠테이션 또는 테스트 모듈로, 두 **TaskNode** 단위 간에 **Write Surface**가 겹치면 **Intra-File Function Isolation**이 정적으로 증명되지 않는 한 동일한 **Wave**에서 실행할 수 없습니다.
_Avoid_: regular file, leaf file

**Intra-File Function Isolation**:
두 **TaskNode** 단위의 **Write Surface** 변경 사항이 동일한 **Standard Module** 내 서로 다른 기존 함수를 대상으로 하며, 이들 사이에 직접적이거나 전이적인 파일 내부 호출 의존성이 전혀 없음을 정적으로 검증한 조건입니다.
_Avoid_: line-level scope, function lock

**Symbol Linking**:
**TaskNode** 명세에 언급된 클래스, 함수/메서드 및 필터링된 대문자 상수 이름을 저장소 파일 경로로 정적 해석하며 모호한 다중 파일 심볼을 가지치기하는 과정입니다. 엄격한 Impact-Only 모드로 동작하여 해석된 파일을 **Impact Radius**에만 추가하고 **Write Surface**는 절대 변경하지 않으며, **Write Surface**가 비어 있을 때 **Spine File**을 제외한 권장 경로를 제시합니다(**Track Slot** 준비 전 **Wave** 단위로 검증됨).
_Avoid_: fuzzy matching, text search

**Impact Radius**:
**TaskNode**의 **Write Surface**를 둘러싼 호출 및 임포트 그래프 이웃으로서, 해당 파일의 변경으로 인해 시맨틱하게 영향을 받을 수 있는 모든 하위 모듈을 포함합니다.
_Avoid_: blast radius, dependency tree

**Namespace Token**:
**TaskNode** 명세에서 선점하는 전역 외부 인터페이스 식별자(예: 명령줄 플래그, 환경 변수 또는 HTTP 라우트)입니다. 두 작업에서 일치하는 **Namespace Token** 항목이 발견되면 **Write Surface** 집합이 교차하지 않더라도 **Type-2 Collision**과 차단성 **ConflictEdge**를 유발합니다.
_Avoid_: global key, symbol name

**Type-1 Collision**:
**Additive Registry** 파일 및 **Intra-File Function Isolation** 조건 밖에서 두 **TaskNode** 단위 간에 발생하는 직접적인 **Write Surface** 교차로, 동시 실행 시 텍스트 병합 충돌 마커를 생성하게 됩니다.
_Avoid_: git conflict, file overlap

**Type-2 Collision**:
*시맨틱 머지 폭탄(Semantic Merge-Bomb)*이라고도 불리는 시맨틱 2차 충돌로, 병렬 **Track Branch** 커밋들이 텍스트 충돌 마커 없이 깨끗하게 병합되더라도 컴파일, 타입, 런타임 불변식 또는 시스템 아키텍처를 손상시킵니다. 이는 상호 배타적인 8개 클래스로 나뉩니다: (A) *시그니처 및 타입 손상*, (B) *동작 및 기본값 드리프트*, (C) **Spine Bucket** *순서 충돌*, (D) **Namespace Token** *충돌*, (E) *공유 리소스 및 수명 주기 경합*, (F) *시맨틱 헬퍼 중복*, (G) *브랜치 간 순환 임포트*, (H) *의존성 매니페스트 및 잠금 파일 드리프트*.
_Avoid_: silent bug, logical conflict

**ConflictEdge**:
코어의 충돌 그래프에서 두 **TaskNode** 단위 사이에 설정되어 동일한 **Wave**에 배치하는 것을 금지하는 제약 간선입니다. 명시적 의존성이나 공유 **Spine File** 또는 **Spine Bucket**에서 비롯되어 엄격한 순차 **Wave** 순서를 요구하는 *방향성 순서 간선*이거나, **Type-1 Collision** 또는 **Type-2 Collision**에서 비롯되어 동일 **Wave** 내 실행만 금지하는 *무방향 비호환 간선*입니다.
_Avoid_: dependency link, blocker

### 3. 웨이브 스케줄링 및 슬롯 격리

**Wave 0**:
첫 번째 병렬 **Wave** 이전에 저장소의 메인 브랜치에서 수행되는 사전 준비 단계로, 이 동안 커밋되지 않은 변경 사항을 정리하고 대상 **Epic** 그룹에 필요한 **Protected Contract** 아티팩트를 확정하며 공유 기반 헬퍼를 추출합니다.
_Avoid_: pre-flight step, setup phase

**WavePlan**:
코어가 구축하는 완전하고 결정론적이며 비순환적인 저장소 스케줄로, 활성 **SDD Kit**의 미완료 **TaskNode** 단위 100%를 **ConflictEdge** 그래프에 따라 정렬된 **Wave** 단계에 배정합니다.
_Avoid_: roadmap, schedule file

**Wave**:
공유 **Barrier Checkpoint**까지 동시에 실행되는 상호 무충돌 **WaveTrack** 배정 집합을 포함하는 단일 벌크 동기 병렬(Bulk Synchronous Parallel) 실행 단계입니다.
_Avoid_: batch, sprint, phase, stage

**WaveTrack**:
단일 **Wave**가 진행되는 동안 하나 이상의 순차적 **TaskNode** 단위를 특정 **Track Slot**에 논리적으로 배정하는 단위입니다.
_Avoid_: slot, worktree, thread, lane

**Track Slot**:
메인 저장소와 무거운 환경 의존성을 공유하며 디렉터리를 삭제하지 않고 원자적 제자리 초기화를 통해 **Wave** 전환 간에 재사용되는 디스크 상의 영구 물리 작업 사본 디렉터리입니다.
_Avoid_: ephemeral worktree, track, container

**Track Branch**:
활성 **Wave** 동안 **Track Slot**에 바인딩되어 **Barrier Checkpoint**에서 메인 브랜치로 통합되는 격리된 버전 관리 브랜치입니다.
_Avoid_: feature branch, task branch

**Track Worker**:
**Track Context**의 안내와 **LockManifest**의 경계 아래에서 배정된 **WaveTrack**을 완료하기 위해 **Track Slot** 작업 디렉터리 내부에서 직접 실행되는 격리된 최상위 에이전트 프로세스입니다.
_Avoid_: subagent, background thread, worker agent

**Track Context**:
실행 전 **Track Slot** 내부에 프로비저닝되는 사람 및 에이전트 가독 운영 브리핑으로, **Track Worker**에게 배정된 **WaveTrack**(및 **TaskNode** 단위), 배타적 **Write Surface**, 추가 전용 **Additive Registry** 규칙, 잠긴 형제 파일 및 이전 **Barrier Feedback**을 알립니다.
_Avoid_: worker prompt, context dump

**LockManifest**:
**Scope Guard**가 강제하는 **Track Slot** 내부의 기계 가독 보안 경계로, 허용된 쓰기 패턴, 공유 **Additive Registry** 경로, 형제 **WaveTrack** 배정이나 **Protected Contract** 규칙이 소유한 금지 파일, 그리고 전용 네트워크 포트와 같은 격리된 런타임 리소스를 정의합니다.
_Avoid_: permission file, acl config, blast radius

**Scope Guard**:
**Track Slot** 내부에서 **Track Worker**의 파일 작업, 터미널 명령 및 파일시스템 쓰기 권한을 가로채어 버전 관리 상태를 깨끗하게 유지하면서 **LockManifest** 외부의 모든 변형을 차단하는 3계층 강제 메커니즘입니다.
_Avoid_: sandbox, linter, firewall

**Scope Escalation**:
**Track Worker**가 **LockManifest**에 의해 금지된 파일을 마주쳤을 때 발동되는 구조화된 런타임 프로토콜입니다. **Wave** 도중 **Track Worker**는 변형을 중단하고 확장 요청을 기록하며, **Barrier Checkpoint**에서 코어는 요청된 파일을 해당 **TaskNode**의 **Write Surface**에 추가하고 **WavePlan**의 나머지를 재스케줄링하여 작업을 이후 **Wave**로 연기합니다.
_Avoid_: lock violation, barrier NACK, permission error

### 4. 배리어 병합 및 복구

**Barrier Checkpoint**:
**Wave** 끝부분에 위치한 동기화 게이트로, 모든 **Track Branch**가 메인 브랜치에 통합되어 다음 **Wave**로 진행하기 전에 **LockManifest** 준수 감사, **Pre-Merge AST Diff Gate** 분석 및 **Checkpoint Quality Gate** 검증을 거칩니다.
_Avoid_: sync point, release gate, merge step

**Pre-Merge AST Diff Gate**:
메인 브랜치로 병합하기 *전에* 병렬 **Track Branch** 헤드 간의 diff를 검사하여 브랜치 간 순환 임포트, 시그니처 또는 기본값 드리프트, 중복 신규 헬퍼 함수, 의존성 잠금 파일 충돌 등 구조적 **Type-2 Collision** 결함을 포착하는 사전 배리어 정적 분석기입니다.
_Avoid_: linter, pre-commit hook

**Checkpoint Quality Gate**:
통합된 메인 브랜치가 정상 상태를 유지하는지 확인하기 위해 **Barrier Checkpoint**에서 실행되는 스택 비종속 프로젝트 검증 검사(예: 자동화 테스트 스위트, 정적 타입 검사 또는 린팅)입니다.
_Avoid_: ci script, smoke test

**Monotonic Status Merger**:
베이스 브랜치와 병합 브랜치 전체에서 가장 높은 **TaskStatus** 순위를 선택하여 무충돌 상태 통합을 보장하는 **Status Tracker** 아티팩트용 결정론적 3-way 조정기입니다.
_Avoid_: yaml resolver, git union merge

**AST Registry Merger**:
**Additive Registry** 파일용 결정론적 구문 트리 3-way 병합기로, 서로소인 임포트, 내보내기 및 새 최상위 정의를 안전하게 결합하며 기존 함수 본문이나 충돌하는 심볼이 변형된 경우 **Partial Barrier Merge**로 안전하게 실패(fail-closed) 처리합니다.
_Avoid_: text merger, regex merger

**Partial Barrier Merge**:
정상적인 **Track Branch** 커밋은 메인 브랜치에 점진적으로 반영하고, 실패한 **WaveTrack** 배정은 정상적인 형제 작업을 폐기하지 않은 채 격리 및 연기하는 배리어 통합 모드입니다.
_Avoid_: best-effort merge, cherry-pick

**Culprit Isolation**:
수용된 정상 프리픽스 위로 후보 **Track Branch** 병합을 순차 재실행함으로써 어떤 특정 **WaveTrack**이 결합된 **Checkpoint Quality Gate**를 깨뜨렸는지 정확히 찾아내는 **Barrier Checkpoint**의 결정론적 격리 절차입니다.
_Avoid_: culprit bisection, git bisect, random retry

**Barrier Feedback**:
**WaveTrack**이 **Barrier Checkpoint**(병합, **Pre-Merge AST Diff Gate** 또는 **Checkpoint Quality Gate**)에서 실패할 때 코어가 방출하는 구조화된 진단 페이로드로, 다음 **Wave**의 **Track Context**에 주입할 수 있도록 실패 단계, 오류 출력 및 **Safety Backup Branch** 참조를 담습니다.
_Avoid_: barrier NACK, error log, scope escalation, crash report

**Safety Backup Branch**:
**Pre-Merge AST Diff Gate** 실패 시 또는 **Partial Barrier Merge** 중에 실패한 **WaveTrack**을 거부하기 전이나 **LIFO Wave Rollback**을 실행하기 전에 자동으로 생성되는 불변 버전 관리 백업 브랜치로, 어떤 **Track Worker** 코드도 영구적으로 유실되지 않도록 보장합니다.
_Avoid_: temp branch, stash, backup ref

**Wave Abort**:
메인 브랜치나 이전에 완료된 **Wave** 이력을 변경하지 않고 모든 **Track Slot** 작업 사본을 현재 메인 브랜치 헤드로 초기화하여 *병합되지 않은* 활성 **Wave**를 취소하는 작업입니다.
_Avoid_: wave rollback, git reset

**LIFO Wave Rollback**:
가장 최근에 *병합된* **Wave**를 엄격히 후입선출(LIFO) 순서로 트랜잭션 되돌리기하는 작업으로, **Safety Backup Branch**를 보존하고 메인 브랜치를 배리어 이전 커밋으로 되돌리며 **Kit Adapter**를 통해 영향받은 **TaskNode** 단위의 **TaskStatus**를 복원합니다.
_Avoid_: git revert, wave abort

### 5. 실행 정책 및 외부 계약

**EffortTier**:
외부 **Routing Override**가 제공되지 않았을 때 폴백으로 **TaskNode**에 배정되는 대략적인 기본 인지 복잡도 힌트(low, medium 또는 high)입니다.
_Avoid_: model tier, cost tier

**TaskStructuralSignals**:
각 **TaskNode**에 대해 계산되어(**Write Surface** 크기, 모듈 중심성, **Spine File** 관여도, 코드 볼륨 및 **ConflictEdge** 차수 포함) 외부 라우팅 시스템을 위해 **WavePlan**으로 내보내지는 결정론적 정적 복잡도 메트릭 벡터입니다.
_Avoid_: token estimate, cost score

**Routing Override**:
외부 라우팅 시스템이나 운영자가 작성하여 **TaskNode**별 모델 선택, 추론 강도 및 실행 모드 재정의를 제공하는 외부 입력 계약으로, **Track Worker**를 실행할 때 기본 **EffortTier**보다 우선 적용됩니다.
_Avoid_: internal router config, model map

**TaskIntentVector**:
*(계획됨)* 코드가 작성되기 전에 **TaskNode**의 명세에서 추출되는 구조화된 시맨틱 의도 여권(intent passport)으로, 제안된 새 유틸리티, 변경되는 동작 불변식, 선점된 **Namespace Token** 항목 및 공유 런타임 리소스를 담습니다.
_Avoid_: embedding, prompt summary

**Intent Collision Classifier**:
*(계획됨)* 잠재적 **Type-2 Collision** 위험에 대비한 예방적 **ConflictEdge** 제약을 주입하기 위해 **WavePlan** 구축 중 파일이 겹치지 않는 **TaskNode** 쌍의 **TaskIntentVector** 여권을 비교하는 선택적 쌍별 분류기입니다.
_Avoid_: llm planner, duplicate checker

**Bounded Cyclic Review**:
엄격한 사이클 예산 내에서 **Track Worker**와 독립 리뷰어가 반복 수행하며, 적격 판정 시 코드를 동결하고 반복적인 수정-파손 진동을 억제하는 자율적 **WaveTrack** 실행 정책입니다.
_Avoid_: infinite agent loop, parent polling

**Run Manifest**:
감사 및 외부 관측성 시스템을 위해 커밋 해시, 변경된 파일, 예방된 **ConflictEdge** 제약 및 **Track Worker** 세션 식별자를 담아 **Track Slot** 초기화 직전에 **Barrier Checkpoint**에서 기록되는 구조화된 실행 사실 원장입니다.
_Avoid_: telemetry log, trace dump

---

## 관계 (Relationships)

- 하나의 저장소에는 여러 **SDD Kit** 프레임워크의 아티팩트가 공존할 수 있으며, 코어는 하나의 **SDD Kit**을 활성화하고 비활성 **SDD Kit** 디렉터리에 대해 공존 진단을 출력합니다.
- 하나의 **SDD Kit**은 정확히 하나의 **Kit Adapter**에 의해 연결되며, 이 어댑터는 아티팩트를 **Epic**별로 그룹화된 **TaskNode** 단위로 변환하고 **Status Tracker** 파일을 식별하며 **Protected Contract** 파일을 보호합니다.
- 모든 **TaskNode**는 **TaskStatus**, **Write Surface**, **Read Surface** 및 **TaskStructuralSignals**를 선언합니다. **Symbol Linking**은 **Impact Radius**만 채우며(**Write Surface**는 변경하지 않음), **Write Surface**가 비어 있을 때 권장 경로를 제시하고 **Track Slot** 준비 전 **Wave** 단위로 검증됩니다.
- 모든 저장소 파일은 **FileRole**(**Spine File**, **Additive Registry** 또는 **Standard Module**)을 부여받으며, 정렬된 순차 디렉터리는 **Spine Bucket**으로 묶입니다.
- 겹치는 **Write Surface** 집합은 **Additive Registry** 또는 **Intra-File Function Isolation**으로 격리되지 않는 한 **Type-1 Collision**을 일으킵니다. **Impact Radius**, **Spine Bucket**, **Namespace Token** 또는 **TaskIntentVector** 전반의 시맨틱 상호작용은 **Type-2 Collision**을 일으킵니다.
- 모든 의존성, **Type-1 Collision** 및 사전 계획 단계의 **Type-2 Collision**(**Intent Collision Classifier**가 예측한 항목 포함)은 **WavePlan**에서 **ConflictEdge**가 됩니다.
- **WavePlan**은 미완료 **TaskNode** 단위의 100%를 **Wave 0**이 선행하는 정렬된 **Wave** 단계들로 분할합니다.
- 각 **Wave**는 상호 무충돌 **WaveTrack** 배정들을 포함하며, 각 **WaveTrack**은 하나의 영구 **Track Slot**, 하나의 **Track Branch**, 하나의 **Track Worker**, 하나의 **Track Context**, 그리고 **Scope Guard**가 강제하는 하나의 **LockManifest**에 바인딩됩니다.
- **Wave** 도중 기록된 **Scope Escalation**은 **Barrier Checkpoint**에서 해결되어 해당 **TaskNode**의 **Write Surface**를 확장하고 이후 **Wave**로 재스케줄링합니다. 실패한 **Barrier Checkpoint**는 **Partial Barrier Merge**와 **Culprit Isolation**으로 원인 트랙을 격리하고, 해당 작업을 **Safety Backup Branch**에 보존하며, 다음 **Wave**의 **Track Context**에 **Barrier Feedback**을 전달합니다.
- **Wave**는 **Pre-Merge AST Diff Gate**, **Monotonic Status Merger**, **AST Registry Merger** 및 **Checkpoint Quality Gate**를 실행하는 **Barrier Checkpoint**에서 종료되며, **Track Slot** 디렉터리를 초기화하기 전에 **Run Manifest**를 기록합니다.
- **Barrier Checkpoint**가 병합되기 전에는 **Wave Abort**를 통해 **Wave**를 취소하며, 메인 브랜치로 통합된 이후에는 **LIFO Wave Rollback**을 통해 가장 최근의 **Wave**를 되돌립니다.
- **TaskStructuralSignals**는 외부 라우팅 시스템으로 내보내지고, **Routing Override**는 **Track Worker** 실행 시 **EffortTier**보다 우선 적용되도록 내부로 유입되며, **Run Manifest**는 외부 관측성 시스템으로 내보내집니다.

---

## 대화 예시 (Example dialogue)

### 1. 다중 키트 수집, 계약 및 심볼 연결

> **개발자:** "이 저장소에는 아직 한 **SDD Kit**의 오래된 아티팩트가 남아 있고, 활성 로드맵은 다른 **SDD Kit**에 있습니다. 게다가 새 **TaskNode** 설명에는 파일 경로 없이 클래스 이름만 적혀 있습니다."
> **도메인 전문가:** "코어가 둘 다 감지하되 미완료 **TaskNode** 단위가 있는 **SDD Kit**만 활성화하고 공존 경고를 출력합니다. 해당 **Kit Adapter**가 작업을 로드하면 **Symbol Linking**이 해석된 경로를 **Impact Radius**에만 배치하고 **Track Slot** 준비 전에 비어 있는 **Write Surface**에 대한 권장 경로를 안내합니다."
>
> **개발자:** "잠깐만요, **TaskNode**에 이미 명시적인 **Write Surface**가 있고 본문에 **Spine File**의 핵심 데이터 모델 클래스도 언급되어 있으면 어떻게 되나요?"
> **도메인 전문가:** "**Symbol Linking**은 **Write Surface**를 절대 변경하지 않으므로 간접 참조된 **Spine File**은 **Write Surface**가 아닌 **Impact Radius**에만 배치되어 잘못된 **ConflictEdge**를 피합니다. 그리고 **Status Tracker**는 **SDD Kit** 규칙에 따라 조정되는 반면 **Epic**의 **Protected Contract**는 **Wave**가 진행되는 동안 읽기 전용으로 잠겨 있다는 점을 기억하세요."

### 2. 파일 겹침 없는 충돌 계획

> **개발자:** "왜 **Write Surface**에 같은 **Additive Registry**를 포함한 두 **TaskNode** 단위는 같은 **Wave**에 배치되고, 마이그레이션 폴더에 완전히 다른 파일을 생성하는 두 작업은 서로 분리되었나요?"
> **도메인 전문가:** "**Additive Registry**는 배리어에서 **AST Registry Merger**가 결정론적으로 조정하므로 병렬 추가를 허용합니다. 반면 마이그레이션 폴더는 **Spine Bucket**입니다. 거기에 두 파일을 동시에 생성하면 시퀀스 번호에서 **Type-2 Collision**이 발생하므로 코어가 방향성 **ConflictEdge**를 추가합니다."
>
> **개발자:** "서로 임포트조차 하지 않는 완전히 별개의 **Standard Module** 파일을 대상으로 하는 두 작업은 어떤가요?"
> **도메인 전문가:** "동일한 명령줄 플래그나 라우트 같은 같은 **Namespace Token**을 선점하지 않는 한 병렬로 실행됩니다. 같은 **Namespace Token**을 선점하면 무방향 **ConflictEdge**가 추가됩니다. 반대로 두 작업이 하나의 **Standard Module**을 공유한다면 **Intra-File Function Isolation**을 증명해야 하며, 그렇지 않으면 서로 다른 웨이브로 분리되어야 합니다."

### 3. 슬롯 격리 및 동적 범위 에스컬레이션

> **개발자:** "**Wave 0**을 마치고 각각의 **Track Slot** 디렉터리에서 세 개의 **Track Worker** 프로세스를 실행했습니다. 작업 도중 한 워커가 형제 **WaveTrack**에 의해 잠긴 유틸리티 파일을 수정해야 한다는 것을 알게 되었습니다."
> **도메인 전문가:** "**Scope Guard**가 **LockManifest**에 따라 즉시 쓰기를 차단합니다. 충돌을 강행하는 대신 **Track Worker**는 **Scope Escalation**을 발동하고 해당 파일의 변형을 중단합니다."
>
> **개발자:** "그러면 나머지 **Wave**도 망가지나요?"
> **도메인 전문가:** "전혀 그렇지 않습니다. **Barrier Checkpoint**에서 정상적인 형제 트랙들은 평소대로 병합됩니다. 코어는 그 유틸리티 파일을 에스컬레이션된 **TaskNode**의 **Write Surface**에 추가하고 **WavePlan**의 다음 **Wave**로 자동 재스케줄링합니다."

### 4. 부분 배리어 병합, 복구 및 롤백

> **개발자:** "**Barrier Checkpoint**에서 **Pre-Merge AST Diff Gate**는 통과했고 **Monotonic Status Merger**가 **Status Tracker**도 조정했는데, 결합된 **Checkpoint Quality Gate**가 실패했습니다. 세 트랙을 모두 잃게 되나요?"
> **도메인 전문가:** "아닙니다. 바로 그것을 방지하는 것이 **Partial Barrier Merge**입니다. **Culprit Isolation**이 수용된 정상 프리픽스 위로 각 **Track Branch**를 순차 재실행하여 정상 브랜치는 반영하고 실패한 **WaveTrack**만 격리합니다."
>
> **개발자:** "실패한 **Track Worker**가 이미 작성한 코드는 어떻게 되나요?"
> **도메인 전문가:** "**Track Slot**을 초기화하기 전에 코어가 해당 커밋들을 **Safety Backup Branch**에 보존하고, 그 **TaskNode**의 **TaskStatus**를 되돌린 뒤 다음 **Wave**의 **Track Context**에 **Barrier Feedback**을 첨부합니다. 병합 전에 취소했다면 **Wave Abort**가 되었을 것이고, 웨이브가 병합된 *이후에* 버그를 발견했다면 **LIFO Wave Rollback**을 실행하게 됩니다."

### 5. 예방적 의도 검사와 좁은 허리(narrow-waist) 외부 계약

> **개발자:** "두 작업 모두 완전히 새로운 경로 정규화 헬퍼를 처음부터 작성하려고 계획 중이면 어떻게 되나요? 아직 함수가 존재하지 않으니 정적 **Impact Radius**에는 겹침이 전혀 보이지 않습니다."
> **도메인 전문가:** "계획된 의도 여권 흐름에서는 각 작업이 제안된 유틸리티와 불변식을 기술하는 **TaskIntentVector**를 부여받습니다. 선택적 **Intent Collision Classifier**가 이 벡터들을 비교하여 어떤 **Track Worker**도 시작되기 전에 예방적 **ConflictEdge**를 삽입하거나 공유 헬퍼를 **Wave 0**으로 끌어올립니다."
>
> **개발자:** "그렇다면 모델 벤치마크, 추론 강도 선택 및 토큰 비용 분석은 어디에 위치하나요?"
> **도메인 전문가:** "이 코어 외부에 위치합니다. 우리는 **WavePlan**으로 **TaskStructuralSignals**를 내보내고, **Routing Override**를 통해 작업별 모델 결정을 내부로 수용하며(생략된 경우에만 **EffortTier**로 폴백), 외부 관측성 도구를 위해 배리어에서 **Run Manifest**를 방출합니다."

---

## 해결된 모호성 (Flagged ambiguities)

- **"Track" / "Worktree" 혼용 (해결됨):** 이전에는 서로 다른 세 개념을 혼용해서 불렀습니다. 다음과 같이 구분합니다: **WaveTrack**은 하나의 **Wave** 내에서의 논리적 스케줄 배정이고, **Track Slot**은 디스크 상의 영구 물리 작업 사본 디렉터리이며, **Track Branch**는 해당 **Wave** 동안 활성 상태인 임시 버전 관리 브랜치입니다.
- **"Story" / "Ticket" / "Issue" vs `TaskNode` (해결됨):** 외부 **SDD Kit** 프레임워크는 작업 항목을 story, ticket 또는 issue라고 부르며, 일부 직렬화된 매니페스트는 호환성을 위해 레거시 키를 유지합니다. 이 도메인 내부에서는 **TaskNode**가 유일한 정규 용어입니다.
- **"Blast radius" vs `Impact Radius` vs `LockManifest` (해결됨):** 이전에는 호출 그래프 전파와 쓰기 잠금 강제 양쪽에 모두 과부하되어 사용되었습니다. 다음과 같이 구분합니다: **Impact Radius**는 **Write Surface** 주변의 시맨틱 호출/임포트 이웃이며, (**Scope Guard**가 강제하는) **LockManifest**는 **Track Slot** 내부의 쓰기 접근 경계입니다.
- **`Spine File` vs `Spine Bucket` vs `Additive Registry` (해결됨):** **Spine File**은 높은 중심성을 가진 단일 기존 파일에 대한 편집을 직렬화하고, **Spine Bucket**은 순차 번호가 매겨진 단일 디렉터리 내부에서 *서로 다른* 새 파일의 생성을 직렬화하며, **Additive Registry**는 **AST Registry Merger**에 의해 조정되는 조건으로 동일 **Wave** 내 동시 추가를 허용합니다.
- **`Type-2 Collision` vs 호출 그래프 시맨틱 간선 (해결됨):** 호출 그래프 **Impact Radius** 겹침은 **Spine Bucket**, **Namespace Token**, **Pre-Merge AST Diff Gate** 검사 및 **Intent Collision Classifier** 예측까지 포괄하는 더 넓은 **Type-2 Collision** 분류 체계(클래스 A–H) 내부의 한 메커니즘(주로 클래스 A)일 뿐입니다.
- **`Scope Escalation` vs `Barrier Feedback` (해결됨):** **Scope Escalation**은 **Wave** 진행 중 **LockManifest**에 의해 차단되었을 때 **Track Worker**가 개시하여 **Barrier Checkpoint**에서 해결되며, **Barrier Feedback**은 병합, **Pre-Merge AST Diff Gate** 또는 **Checkpoint Quality Gate** 검사 실패 시 코어가 **Barrier Checkpoint**에서 방출합니다.
- **`Wave Abort` vs `LIFO Wave Rollback` (해결됨):** **Wave Abort**는 메인 브랜치를 건드리지 않고 **Track Slot** 디렉터리 내부에서 *병합되지 않은* **Wave**를 취소하며, **LIFO Wave Rollback**은 **Safety Backup Branch** 보존 및 **TaskStatus** 초기화와 함께 메인 브랜치에서 가장 최근에 *병합된* **Wave**를 트랜잭션 방식으로 되돌립니다.
- **`EffortTier` vs `Routing Override` 및 외부 팩토리 시스템 (해결됨):** 구체적인 외부 라우팅 또는 관측성 제품은 이 용어집 외부의 별도 제한된 컨텍스트(bounded context)에 속합니다. 이 도메인은 좁은 허리 포트(**TaskStructuralSignals**, **Routing Override**, **Run Manifest**)만 소유하며 **EffortTier**는 오직 대략적인 기본 폴백으로만 유지합니다.
