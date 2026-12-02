# 🏛️ SDD-Parallel — 시스템 아키텍처 단일 진실 공급원 (SSOT)

<p align="center">
  <b>🌐 언어 / Language:</b>
  <a href="../../../ARCHITECTURE.md">English</a> |
  <a href="../zh-CN/ARCHITECTURE.md">简体中文</a> |
  <a href="../es/ARCHITECTURE.md">Español</a> |
  <a href="../pt-BR/ARCHITECTURE.md">Português (BR)</a> |
  <a href="../ja/ARCHITECTURE.md">日本語</a> |
  <b>한국어</b> |
  <a href="../ru/ARCHITECTURE.md">Русский</a>
</p>

**버전:** 0.2.3  
**상태:** 승인된 아키텍처 기준선 (SSOT)

---

## 1. 아키텍처 모듈 개요

`sdd-parallel` 시스템은 정규 **TaskNode** 그래프 표현(`src/sdd_parallel/models.py`)을 통해 조율되는 세 개의 느슨하게 결합된 서브시스템으로 구성됩니다:

```mermaid
flowchart LR
    subgraph Adapters["서브시스템 1: 다형적 Kit Adapter (SDDAdapterProtocol)"]
        A1["BMAD Adapter\n(v6 sprint-status.yaml & v7 이니셔티브 tickets.toml)"]
        A2["Spec Kit Adapter\n(.specify/specs/*/tasks.md + 공식 확장)"]
        A3["GSD Adapter\n(.planning/phases/*-PLAN.md + STATE.md)"]
        A4["OpenSpec Adapter\n(openspec/changes/*/tasks.md + v1.16+ 헤딩)"]
        A5["Beads Adapter\n(.beads/issues.jsonl + dolt DB 동기화)"]
        A6["Custom Manifest Adapter\n(.parallel/custom-kit.yaml)"]
    end

    subgraph Engine["서브시스템 2: 헥사고날 DAG 엔진 및 충돌 해결기"]
        E1["ASTHotspotScanner\n(3단계 휴리스틱 & Symbol Linking)"]
        E2["CRGSidecarAdapter\n(code-review-graph v2.3.9 가중 호출 그래프 WAL)"]
        E3["BSPWaveScheduler\n(탐욕적 First-Fit WavePlan, K-Tracks, 체크포인트)"]
    end

    subgraph Actuation["서브시스템 3: Track Slot 프로비저너, WaveRunner & Barrier Checkpoint"]
        W1["prepare / claim-track / WaveRunner\n(Track Slot track-<id> + 제자리 리셋)"]
        W2["3계층 Scope Guard\n(PreToolUse + Terminal Guard + OS chmod a-w)"]
        W3["Barrier Checkpoint (verify-wave / merge)\n(Pre-Merge AST Diff Gate + Monotonic Status Merger + Checkpoint Quality Gate)"]
    end

    Adapters --> E1 & E2
    E1 & E2 --> E3
    E3 --> W1
    W1 --> W2 --> W3
```

### 1.1. 헥사고날 어댑터 아키텍처 및 `SDDAdapterProtocol`

포트 및 어댑터(헥사고날 아키텍처) 원칙에 따라, `sdd-parallel` 코어는 엄격하게 타입이 지정된 `SDDAdapterProtocol` **Kit Adapter** 계약(`src/sdd_parallel/adapters/__init__.py`)을 통해서만 모든 **SDD Kit** 프레임워크와 상호작용합니다. 코어 엔진에는 도메인 경로 하드코딩이나 키트별 분기 로직이 일절 포함되어 있지 않습니다:

```python
class SDDAdapterProtocol(Protocol):
    """모든 SDD 키트에 걸친 공통 어댑터 계약."""

    kit_id: str

    def __init__(self, repo_root: Path) -> None: ...

    def detect(self) -> bool:
        """저장소 내 해당 SDD 프레임워크의 존재 마커를 감지합니다."""
        ...

    def load_tasks(
        self,
        include_done: bool = False,
        plan_source: str = "auto",
    ) -> list[TaskNode]:
        """로드맵/백로그 산출물을 정규 TaskNode 모델로 파싱합니다."""
        ...

    def reset_tasks_status(
        self,
        task_ids: Sequence[str],
        target_status: str = "ready-for-dev",
    ) -> None:
        """트랜잭션 LIFO Wave Rollback 시 TaskStatus를 다형적으로 되돌립니다."""
        ...

    def cleanup_wave_artifacts(
        self,
        wave_id: int,
        task_ids: Sequence[str],
    ) -> None:
        """Wave를 위해 생성된 임시 명세 및 산출물을 정리합니다."""
        ...

    def check_wave_zero_blockers(self, wave: Wave | None = None) -> list[str]:
        """프레임워크별 Wave 0 사전 조건(Clean Git, 컴파일된 컨텍스트, 체크리스트)을 검증합니다."""
        ...

    def check_preflight_context_gate(self, wave: Wave) -> list[str]:
        """병렬 WaveTrack 생성 전에 사전 컴파일된 Epic 컨텍스트 파일을 검증합니다."""
        ...

    def get_allowed_write_globs(self, track: WaveTrack) -> list[str]:
        """Track Slot 내에서 수정이 허용된 프레임워크 메타데이터 glob 패턴을 반환합니다."""
        ...

    def get_forbidden_files(self, wave: Wave, track: WaveTrack) -> dict[str, str]:
        """프레임워크별 Protected Contract 파일 및 불변 명세를 매핑합니다."""
        ...

    def get_track_env_vars(self, track: WaveTrack) -> dict[str, str]:
        """WaveTrack 실행에 주입되는 키트별 환경 변수를 반환합니다."""
        ...

    def prepare_worktree_overlay(self, worktree_path: Path, track: WaveTrack) -> list[str]:
        """Track Slot에 키트별 오버레이 파일을 주입하고 git exclude 항목을 반환합니다."""
        ...

    def verify_track_spec_scope(
        self,
        worktree_path: Path,
        track: WaveTrack,
        forbidden_files: dict[str, str],
    ) -> list[str]:
        """병합 전 Track Slot 내부의 명세 수준 스코프 제약을 검증합니다."""
        ...

    def render_worker_command(self, track: WaveTrack) -> str:
        """Track Worker run-guide 및 Autopilot 모드를 위한 네이티브 CLI 명령어를 렌더링합니다."""
        ...

    def default_artifacts_dir(self) -> Path:
        """생성된 WavePlan 및 리포트 산출물의 기본 출력 디렉터리를 반환합니다."""
        ...

    def get_status_files(self) -> list[str]:
        """Monotonic Status Merger를 통해 조정되는 Status Tracker 파일의 상대 경로를 반환합니다."""
        ...

    def get_change_worktree(self, change_id: str) -> Path | None:
        """change_id에 대해 프레임워크가 할당한 기존 Track Slot 경로를 반환합니다(있는 경우)."""
        ...

    def update_state_on_merge(
        self,
        wave_number: int,
        merged_task_ids: Sequence[str],
    ) -> Path | None:
        """Wave K Barrier Checkpoint 통합 이후 프레임워크 상태/DB를 동기화합니다."""
        ...
```

### 1.2. 책임 분담 매트릭스: 범용 코어 엔진 vs 다형적 **Kit Adapter**

아키텍처 경계는 **SDD Kit** 파싱과 범용 동시성 제어를 명확하게 분리합니다:

| 파이프라인 단계 / 관심사 | 담당 서브시스템 | 아키텍처 역할 및 메커니즘 |
| :--- | :---: | :--- |
| **산출물 파싱 및 `TaskNode` 변환** | **Kit Adapter** | **SDD Kit** 포맷(YAML, Markdown 체크리스트, JSONL, TOML)을 파싱합니다. 항목을 정규 **TaskNode** 객체(`write_files`, `read_files`, `depends_on`)로 변환합니다. |
| **Wave 0 차단 조건 및 사전 비행 게이트** | **Kit Adapter** | 키트별 준비성 게이트(`check_wave_zero_blockers`, `check_preflight_context_gate`)를 강제합니다: clean git 상태, BMAD의 **Epic** 컨텍스트 파일, Spec Kit의 체크리스트 위생 검사. |
| **AST `FileRole` 분류 및 `Symbol Linking`** | `Core Engine` | **Spine File**, **Additive Registry** 및 **Standard Module** 파일을 분류하고 심볼을 **Write Surface** / **Impact Radius**에 연결하는 3단계 정적 분석기(`ASTHotspotScanner`). |
| **시맨틱 `Impact Radius`** | `Core Engine` | `CRGSidecarAdapter`(`code-review-graph v2.3.9` WAL)를 사용하여 가중 호출 그래프 **Impact Radius**($W_A \cap I_B$)를 계산합니다. |
| **`WavePlan` 분할 (BSP 스케줄러)** | `Core Engine` | 100% **TaskNode** 커버리지와 Kahn 비순환성을 보장하면서 **Wave**당 무충돌 **WaveTrack** 단위를 배정하는 결정론적 탐욕 `First-Fit` `BSPWaveScheduler`. |
| **`Track Slot` 프로비저닝** | `Core Engine` + **Kit Adapter** | 코어는 영구 **Track Slot** 디렉터리(`track-<id>`) 및 OS 권한(`chmod a-w`)을 프로비저닝합니다. **Kit Adapter**는 `get_allowed_write_globs()` 및 `get_forbidden_files()`를 제공합니다. |
| **`Track Worker` 실행 지침** | **Kit Adapter** | 네이티브 워커 명령어(`/speckit.implement`, `/gsd-execute-phase`, `/openspec-apply`, `bd update`, `/bmad-build`, 또는 커스텀 `worker_command` 템플릿)를 생성합니다. |
| **3계층 `Scope Guard`** | `Core Engine` | **LockManifest**에 대해 `PreToolUse` 훅, Terminal Guard 명령어 가로채기(`Bash`, `run_command`), OS 읽기 전용 잠금을 강제합니다. |
| **Depth-0 `WaveRunner` 실행** | `Core Engine` | 프로세스 트리 타임아웃 및 `.tmp/runner-session.json` 상관관계 추적과 함께 **WaveTrack** 프로세스를 동시 실행합니다(`SingleShotExecutionPolicy`, `BoundedCyclicReviewPolicy`). |
| **`Monotonic Status Merger`** | **Kit Adapter** + `Core` | 코어가 배리어 git 병합을 오케스트레이션하고, 전용 반격자 조정기(`status_merger.py`)가 충돌 마커 없이 **Status Tracker** 파일을 병합합니다. |
| **병합 후 상태 및 DB 동시 일관성** | **Kit Adapter** + `Core` | 다형적 `update_state_on_merge()`가 3-way 병합 직후 내장 엔진(예: `bd import --allow-stale`를 통한 Beads Dolt DB) 및 모놀리식 로그(`.planning/STATE.md`)의 동기화를 보장합니다. |
| **`LIFO Wave Rollback`** | `Core Engine` + **Kit Adapter** | 코어는 **Safety Backup Branch**(`backup/wave-<K>-before-rollback-*`)를 생성하고 `HEAD`를 초기화합니다; **Kit Adapter**는 `reset_tasks_status()`를 통해 **TaskStatus**를 다형적으로 되돌립니다. |

### 1.3. 다중 키트 공존 및 Fail-Closed 모호성 가드

저장소에는 종종 여러 **SDD Kit** 프레임워크의 산출물이 공존합니다(예: GitHub Spec Kit의 활성 `.specify/`와 함께 존재하는 레거시 `_bmad-output/`, 또는 GSD 구현 페이즈와 짝을 이룬 OpenSpec RFC):
1. **명시적 우선순위:** `--kit <name>` CLI 옵션 또는 `.parallel-config.json` / `pyproject.toml`의 `"default_kit"` 키가 절대적 우선순위를 가집니다.
2. **Fail-Closed 모호성 가드 (`kit="auto"`):** `get_adapter()`는 감지된 모든 **Kit Adapter**에 `load_tasks(include_done=False)`로 질의합니다. 오직 하나의 프레임워크에만 미완료 **TaskNode** 단위가 포함된 경우(`len(active_tasks) > 0`) 해당 프레임워크가 자동 활성화됩니다. 두 개 이상의 프레임워크에 동시에 미완료 **TaskNode** 단위가 포함되어 있으면 `get_adapter()`는 `AmbiguousMultiKitError`(CLI 종료 코드 `1`)를 발생시켜 fail-closed로 중단하고, 운영자에게 `--kit <name>`을 전달하거나 `"default_kit"`을 구성하도록 안내합니다.
3. **진단 원격 측정:** `diagnose_multi_kit_coexistence()`는 활성 키트가 결정된 후 파이프라인을 중단하지 않고 공존하는 **SDD Kit** 프레임워크에 대한 경고를 출력합니다.
4. **기본 거부 경계 (`LockManifest`):** 각 **Track Slot** 내부의 쓰기 격리는 `.parallel-lock.json`의 기본 거부(default-deny) `allowed_write_globs`(트랙의 **Write Surface**, `tests/**`, `.tmp/**`, `adapter.get_allowed_write_globs()`로만 변경 제한)와 형제 **WaveTrack** 스코프 및 **Protected Contract** 산출물을 위한 명시적 `forbidden_files`의 조합으로 강제됩니다.

---

## 2. 수학적 충돌 모델 및 파일 분류 체계

각 미완료 **TaskNode** $T_i$에 대해 엔진은 다음을 평가합니다:
- $W(T_i)$ — **Write Surface**: **TaskNode**가 생성하거나 변경하는 파일 집합(`write_files`).
- $R(T_i)$ — **Read Surface**: **TaskNode**가 선행 조건으로 읽거나 임포트하는 파일 집합(`read_files`).
- $I(T_i)$ — **Impact Radius**: `CRGSidecarAdapter`(`code-review-graph v2.3.9`, 메서드 `get_impact_radius_sql`, `resolution="direct"`, `min_impact_score=0.5`, 간선 `CALLS=1.0`, `INHERITS/IMPLEMENTS/OVERRIDES=0.9`, `TESTED_BY=0.8`, `IMPORTS_FROM=0.7`에 따른 감쇄 $\gamma = 0.7$)를 통해 계산되며, 선택적으로 **Symbol Linking** 컨텍스트 읽기 참조로 보강되는 $W(T_i)$ 주변의 가중 의존성 이웃.

### 2.1. 코드베이스의 세 가지 `FileRole` 클래스

1. **Spine File (`FileRole.SPINE`):**
   - 스키마 정의, 계약 명세(`is_contract_file()`), 전역 중간 표현 및 순차적 마이그레이션/스키마 모듈(`SCHEMA_VERSION`, `auto_migrate`, `models.py`/`schema.py`, 또는 위상 중심성 $\text{In-Degree} \ge 5$).
   - **규칙:** **Write Surface**에 동일한 **Spine File**을 공유하는 **TaskNode** 단위는 **절대 같은 Wave에 배정되지 않으며** 엄격한 의존성 체인(`SPINE_ORDER`)으로 직렬화됩니다.
2. **Additive Registry (`FileRole.ADDITIVE_REGISTRY`):**
   - 기능들이 독립적인 명령어나 내보내기를 등록하는 상위 진입점(`@app.command`가 있는 `cli.py`, `@mcp.tool`이 있는 `mcp/server.py`, `__all__`이 있는 `__init__.py`).
   - *아키텍처 불변성 (ADR-0002):* 공유 포맷팅 유틸리티(`console.py`, `markdown.py`, `egress/`)는 **Additive Registry** 분류에서 엄격히 제외되며 **Standard Module**(`FileRole.STANDARD`)로 유지됩니다.
   - **규칙:** 순수하게 **Additive Registry** 파일에서만 교차하는 **TaskNode** 단위는 `.tmp/track-context.md`의 **Track Context**에 추가 전용 지침을 주입한 상태로 별도의 **Track Slot** 디렉터리에서 **동시 실행될 수 있습니다**. **Status Tracker** 산출물에 대해서는 결정론적 3-way 조정이 보장됩니다(`status_merger.py`). Python **Additive Registry** 파일(`cli.py`, `__init__.py`, `*/mcp/server.py`)은 **AST Registry Merger**(`registry_merger.py`: 비중복 헤더 임포트, `__all__`, 직교하는 최상위 함수/명령어)를 통해 병합되며, 기존 함수 본문이나 충돌 심볼이 변경된 경우 fail-closed 폴백(`None` $\to$ **Partial Barrier Merge**)으로 전환됩니다.
3. **Standard Module (`FileRole.STANDARD`):**
   - 일반 비즈니스 로직, 어댑터, 프레젠테이션 및 테스트 모듈.
   - **규칙:** **Write Surface** 교차 $W(A) \cap W(B) \neq \emptyset$는 **Intra-File Function Isolation**이 검증되지 않는 한 **Type-1 Collision**을 생성합니다: 즉, 명세가 `shared_function_notes`에 서로 다른 함수를 선언하고 `ASTHotspotScanner.are_functions_isolated()`가 두 함수가 모두 존재하며 파일 내부의 직접 또는 전이적 호출 간선이 0개임을 입증해야 합니다(`_has_isolated_function_scope`, `UNRESOLVED_CALL` 시 fail-closed). **Standard Module** 파일은 **Impact Radius** 계산에서 절대 면제되지 않습니다.

### 2.2. 3단계 정적 AST 파이프라인, `Symbol Linking` 및 토큰 추출 (`ASTHotspotScanner`)

**불변 원칙 7 (안티 오버피팅 및 불변 원칙 우선 아키텍처)**을 준수하여 파일 역할은 하드코딩된 프로젝트 이름 없이 동적으로 결정됩니다(`src/sdd_parallel/ast_scanner.py`):
1. **1단계 (시그니처 및 심볼 인덱싱):** 마이그레이션 키워드(`_SPINE_KEYWORDS = ("SCHEMA_VERSION", "auto_migrate", "_migrate_v")`)를 스캔 $\to$ `has_schema_version`을 설정하고, 최상위 클래스, 함수 및 대문자 상수를 `_symbols_to_files`에 인덱싱합니다.
2. **2단계 (임포트 그래프 및 데코레이터 검사):** `Import`/`ImportFrom` 노드를 순회하여 In-Degree(`len(meta.imported_by)`)를 계산하고, 토큰 경계가 적용된 수신자 힌트(`@app.command`, `@router.get`, `@mcp.tool` 등에 대한 `_ROUTER_RECEIVER_HINTS`; 단순 `@get`/`@register`/`@command` 및 `@cache_client.get` 같은 비라우터 수신자는 `FileRole.STANDARD`로 유지)를 사용하여 `decorator_list`의 등록 패턴을 검사합니다.
3. **3단계 (결정론적 분류 `SPINE > ADDITIVE_REGISTRY > STANDARD`):**
   - 테스트(`tests/`, `test_*.py`, `*_test.py`) $\to$ 항상 `STANDARD`.
   - `SPINE`: `DEFAULT_CONTRACT_GLOBS`(`**/schemas/**`, `**/schema.py`, `**/models/**`, `**/migrations/**`, `**/versions/**`, `openapi.json`, `openapi.yaml`, `*.proto`)와 일치하는 `is_contract_file(rel_path, self.contract_globs)`, 또는 `has_schema_version == True`, 또는 `{"models.py", "schema.py"}`에 속하는 파일명, 또는 위상 중심성 $\text{In-Degree} \ge 5$를 통해 우선 검사됩니다.
   - **Spine Bucket (클래스 C):** `extract_spine_bucket()`으로 매핑된 `DEFAULT_SPINE_BUCKET_GLOBS`(`**/migrations/**`, `**/versions/**`, `docs/adr/**`)는 동일한 정렬 디렉터리 내에 서로 다른 이름의 파일을 생성하는 동시 **TaskNode** 단위를 직렬화합니다.
   - `ADDITIVE_REGISTRY`: `has_registry_decorators == True` $\lor$ 파일명이 `{"cli.py", "__init__.py"}`에 속함 $\lor$ `*/mcp/server.py`.
   - `STANDARD`: 나머지 모든 모듈.
4. **Symbol Linking (`link_task_symbols` / `link_tasks`, 컨텍스트 읽기 vs 대상 쓰기 불변식):**
   - `FileRole`을 검사하지 않고 **TaskNode**의 제목, 설명 및 메모에서 참조된 클래스, 함수 및 대문자 상수 이름을 저장소 파일 경로로 해석합니다.
   - **TaskNode**의 **Write Surface**(`write_files`)가 초기에 비어 있는 경우(심볼 전용 명세), 해석된 파일이 `write_files`를 채웁니다(제목 심볼을 우선 배치).
   - `write_files`가 이미 비어 있지 않은 경우, 다른 파일에서 추가로 참조된 심볼은 컨텍스트 읽기(Context-Read) 의존성으로 간주되어 **Impact Radius**(`impact_files`)에만 엄격하게 추가되므로 거짓 **Spine File** 직렬화를 유발하지 않으면서 **Type-2 Collision** 검사($W_A \cap I_B \neq \emptyset$)를 보존합니다.
5. **네임스페이스 토큰 추출 (클래스 D):** `extract_namespace_tokens()`가 작업 설명에서 정규화된 CLI 플래그(`ns:CLI:--flag`), 환경 변수(`ns:ENV:VAR`), HTTP 라우트(`ns:ROUTE:METHOD /path`)를 추출하여(읽기 전용 섹션 및 부정 절 필터링) 파일 간 **Type-2 Collision** 위험을 감지합니다.
6. **다중 언어 경계 (Polyglot Boundary):** 내장 무의존성 AST 파싱(`ast_scanner.py`, `registry_merger.py`)은 Python을 네이티브로 대상으로 합니다; JS/TS, Go, Rust 및 Java 저장소의 계획 및 배리어 안전성은 `code-review-graph`(Tree-sitter), `DEFAULT_CONTRACT_GLOBS`, `DEPENDENCY_DRIFT` 및 **Partial Barrier Merge**에 의존합니다.

### 2.3. 충돌 그래프 간선 유형 (`ConflictEdge`)

1. **`EXPLICIT_DEP` (유향 간선 $A \to B$):** 로드맵 또는 데이터 흐름 요구사항에 선언된 명시적 의존성입니다. 작업 $B$는 $\text{wave}(B) > \text{wave}(A)$인 웨이브에서 실행됩니다.
2. **`SPINE_ORDER` (유향 간선 $A \to B$):** **Spine File**을 수정하거나 **Spine Bucket**(`extract_spine_bucket()`, 클래스 C — 예: 데이터베이스 마이그레이션 `005_a.sql` vs `005_b.sql`)을 공유하는 순차 체인입니다.
3. **`DIRECT_COLLISION` (무향 **Type-1 Collision** 간선 $A \leftrightarrow B$):** **Intra-File Function Isolation** 외부에서 $W(A) \cap W(B) \setminus \text{AdditiveRegistries} \neq \emptyset$인 경우입니다. 작업 $A$와 $B$는 동일한 **Wave**를 공유할 수 없습니다($\text{wave}(A) \neq \text{wave}(B)$).
4. **`SEMANTIC_COLLISION` (무향 **Type-2 Collision** 간선 $A \leftrightarrow B$):** $(W(A) \cap I(B)) \cup (W(B) \cap I(A)) \neq \emptyset$인 경우입니다. 작업 $A$가 작업 $B$의 **Impact Radius** 내 모듈을 수정합니다.
5. **`NAMESPACE_COLLISION` (무향 **Type-2 Collision** 간선 $A \leftrightarrow B$, 클래스 D):** 서로 다른 파일 간에 **Namespace Token** 항목(`ns:CLI:*`, `ns:ENV:*`, `ns:ROUTE:*`)이 겹치는 경우입니다.

---

## 3. 핵심 런타임 산출물 계약

### 3.1. `Track Context` 계약 (`.tmp/track-context.md` & `ACTIVE_TRACK.md`)

각 **Track Slot** 내부에서 `sdd-parallel prepare --wave K`에 의해 생성되어 **Track Worker** 컨텍스트에 주입됩니다(`ACTIVE_TRACK.md`는 `git info/exclude`를 통해 마스킹된 IDE HUD를 제공합니다):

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

### 3.2. 런타임 `LockManifest` (`.parallel-lock.json`)

서브 밀리초 단위 접근 평가를 위해 `PreToolUse` **Scope Guard** 훅이 파싱하는 기계 가독 보안 경계입니다(직렬화된 스키마는 하위 호환성을 위해 와이어 키 `"stories"`를 유지합니다):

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

## 4. 비침습적 기술 메커니즘 및 6-Kit 지원

### 4.1. 비침습적 환경 동기화 및 작업 트리 무오염 보장

6개 모든 **SDD Kit** 프레임워크에서 **Track Worker** 프로세스가 `git status --porcelain == ""` 상태로 시작하도록 보장합니다:
1. **Track Context**는 `.tmp/track-context.md` 및 `ACTIVE_TRACK.md`에 기록됩니다(`.tmp/`는 `.gitignore`에, `ACTIVE_TRACK.md`는 `git info/exclude`에 포함).
2. **LockManifest**는 `.parallel-lock.json`에 기록됩니다(`.gitignore` / `git info/exclude`를 통해 마스킹).
3. **환경 동기화 (`sync_environment()`):** `prepare_wave()` 도중 무거운 의존성 디렉터리(`.venv`, `node_modules`, `.cache`)와 환경 파일(`.env`, `.env.local`, `.env.development`)이 `repo_root`에서 **Track Slot**으로 연결 또는 복사되고 `.git/worktrees/<worktree-name>/info/exclude`에 추가됩니다.
4. **키트 오버레이:** 프레임워크별 런타임 심(예: BMAD용 `_bmad/custom/bmad-build.user.toml` 또는 GitHub Spec Kit용 `SPECIFY_FEATURE` 주입)은 `info/exclude`를 통해 격리됩니다.
5. 6개 모든 프레임워크에서 `git status --porcelain`은 **100% 깨끗한 상태**로 유지되어 dirty-tree 중단 및 커밋되지 않은 린터 오염을 방지합니다.

### 4.2. Wave 0 계약 검증 및 `Protected Contract` 잠금

**Wave** 계획 또는 실행이 시작되기 전에 `sdd-parallel`은 **Wave 0** 준비 상태를 감사하고 **Protected Contract** 산출물을 동결합니다(`get_forbidden_files()`):
- **GitHub Spec Kit:** `.specify/specs/**/tasks.md`를 검증하고 공식 확장 패키지(`extension.yml` & `commands/`)를 제공합니다. `.specify/memory/constitution.md`, `.specify/feature.json`, `spec.md`, `plan.md` 및 `data-model.md`를 잠급니다.
- **GSD (Get Shit Done):** Artifact Hijack을 통해 페이즈 계획 `.planning/phases/*-PLAN.md`를 수집하고, `.planning/STATE.md`, `.planning/ROADMAP.md`, `.planning/PROJECT.md` 및 `.planning/REQUIREMENTS.md`를 잠급니다.
- **OpenSpec:** CommonMark 후행 해시(`## Title ##`, v1.16.1 `#2205`)를 지원하는 변경 제안 `openspec/changes/*/tasks.md`를 수집하고, `openspec/project.md`, `openspec/specs/**`, `openspec/config.yaml`, `.openspec.yaml` 및 형제 변경 디렉터리를 잠급니다.
- **Beads:** `.beads/issues.jsonl`(또는 `beads.jsonl`)을 파싱하고 `.beads/config.yaml`을 잠그며, 병합 시 `bd import --allow-stale`을 통한 자동 Dolt DB 동기화를 수행합니다.
- **BMAD Method:** v6 레거시 산출물 및 v7 네이티브 이니셔티브 트리(`tickets.toml`, `story-*-plan.md`, `REVIEW`로 매핑되는 `built` 상태)를 지원합니다; **Wave 0** / 사전 비행 게이트는 v6에서 컴파일된 `epic-<N>-context.md` 또는 v7에서 `tickets.toml` 불변성을 검증합니다.
- **Custom SDD Manifest:** `sdd-parallel init-custom`으로 초기화된 선언형 `.parallel/custom-kit.yaml` 매니페스트를 수집하고, `forbidden_files`에 선언된 경로를 잠급니다.

### 4.3. `CRGSidecarAdapter`를 통한 시맨틱 `Impact Radius` 계산

개발자 환경을 불안정하게 만들지 않으면서 **Type-2 Collision** 위험을 포착하기 위해:
1. **메인 저장소 루트 앵커링:** `CRGSidecarAdapter`는 `main_repo_root`로 `code-review-graph v2.3.9`를 초기화하고 워크트리 상대 경로를 변환하여 `GraphRootMismatchError`를 방지합니다.
2. **WAL 모드 호환성:** `get_impact_radius_sql`이 임시 테이블(`CREATE TEMP TABLE _impact_seeds`)을 생성하므로 연결은 메인 저장소 프로세스의 표준 SQLite WAL 모드(`.code-review-graph/graph.db`)에서 동작합니다.
3. **Tree-Sitter 노이즈 억제:** 쿼리는 `resolution="direct"` 및 `min_impact_score=0.5`를 강제하여 해석되지 않은 다형적 메서드 호출을 필터링합니다.

### 4.4. 다형적 `Monotonic Status Merger`

**Barrier Checkpoint** 병합(`sdd-parallel merge --wave K`) 시 **Status Tracker** 진행 상태는 프레임워크 전반에 걸쳐 결정론적으로 조정됩니다(`get_status_merger()`를 통한 `status_merger.py`):
1. **BMAD (`sprint-status.yaml`, `stories.yaml`, `story-*-plan.md`):** 단조 순위 반격자(monotonic rank semi-lattice):
   $$\text{Rank}: \quad \texttt{backlog} (0) < \texttt{ready-for-dev} (1) < \texttt{in-progress} (2) < \texttt{review / built} (3) < \texttt{done / dropped} (4)$$
   YAML 스타일과 주석을 보존하면서 $\max(\text{rank}(base), \text{rank}(ours), \text{rank}(theirs))$를 선택합니다; `merge_markdown_ticket_status()`는 마크다운 프런트매터 `status:` 필드를 조정합니다.
2. **GitHub Spec Kit 및 OpenSpec (`tasks.md` 마크다운 체크리스트):** `merge_markdown_task_checklists(base, ours, theirs)`가 `- [ ] <id>: <desc>` 또는 `- [ ] <desc>`와 일치하는 항목을 조정합니다. 어느 브랜치에서든 작업을 완료로 표시하면 최종 상태가 `[x]`로 전환됩니다($\max(\text{todo}, \text{done}) = \text{done}$).
3. **Beads (`.beads/issues.jsonl`):** `merge_beads_issues_jsonl(base, ours, theirs)`가 JSONL 레코드를 스트리밍하고 `id`로 매칭하여 이슈 상태를 단조롭게 전진시킵니다(`open < in-progress < closed`).
4. **GSD 병합 후 커밋:** `update_state_on_merge()`를 통해 완료된 페이즈 작업을 종합하고 갱신된 페이즈 상태를 `.planning/STATE.md`에 커밋합니다.
5. **Custom Manifest:** `.parallel/custom-kit.yaml`의 `status_ranks`는 `CustomManifestAdapter.load_tasks()` 도중 커스텀 상태 문자열을 정규 **TaskStatus** 값으로 매핑합니다; **Barrier Checkpoint**에서 `get_status_merger()`는 `custom-kit.yaml`을 직접 읽지 않고 파일 경로/확장자(YAML `sprint-status`, 마크다운 `tasks.md` / 티켓 파일, 또는 Beads `.jsonl`)에 따라 적절한 3-way 병합기를 선택합니다.
6. **UTF-8 BOM 보호 (`utf-8-sig`):** 모든 **Status Tracker** 및 설정 파일 I/O는 `utf-8-sig` 인코딩을 사용하여 보이지 않는 Windows PowerShell BOM 마커(`\ufeff`)를 무해화합니다.

### 4.5. 고정 `Track Slot` 디렉터리 (`track-<id>`) 및 제자리 리셋 ($O(1)$ 공간 점유, ADR-0003)

**Wave**마다 파일시스템 디렉터리를 다시 생성하는 대신, 오케스트레이터는 $K = \text{max\_tracks}$개의 고정 풀로 영구 **Track Slot** 디렉터리(`track-a`, `track-b`, ..., `track-<id>`)를 프로비저닝합니다:
- **기본 레이아웃 (`layout="local"`):** 슬롯은 저장소 내부 `.worktrees/<track_id>`에 프로비저닝됩니다. `--antigravity-layout`을 전달하면 `~/.gemini/antigravity/worktrees/<Project>/<track_id>`에 슬롯을 배치하고 `.worktrees/<track_id>`에 정션/심볼릭 링크 포인터를 생성합니다.
- **Git 2.48 워크트리 가드:** 슬롯 프로비저닝은 절대 해석 경로와 함께 `git -c worktree.useRelativePaths=false worktree add ...`를 엄격히 강제하여, Git `< 2.48`을 실행하는 컨테이너를 위해 Git 2.48+가 `.git/config`에 `extensions.relativeWorktrees`를 주입하는 것을 방지합니다.
- **제자리 리셋 (In-Place Reset):** **Wave** 단계 간 전환 시 디렉터리가 디스크에 그대로 남아 있어 IDE 창의 `Missing Folder` 오류를 제거합니다. 각 **Track Slot**은 다음을 통해 **Track Branch**를 원자적으로 재바인딩합니다:
  ```powershell
  git checkout -B parallel/<track_id> <resolved_base> ; git clean -fd
  ```

### 4.6. 3계층 심층 방어 `Scope Guard` 및 `Scope Escalation`

1. **1계층 (PreToolUse 훅 및 Claude Code 샌드박스):** `.parallel-lock.json`에 대해 파일 변경 도구(`write_to_file`, `replace_file_content`, `multi_replace_file_content`, `write_file`, `edit_file`, `Write`, `Edit`, `MultiEdit`, `NotebookEdit`) 및 명령어 실행기를 가로챕니다(`blast_radius_guard.py`). `"permissions": {"blockWritesOutsideWorkingDirectories": true}`가 설정된 `.claude/settings.local.json`을 자동 프로비저닝합니다(`info/exclude`로 마스킹).
2. **2계층 (Terminal Guard):** 셸 실행 도구(`Bash`, `bash`, `run_command`, `execute_command`, `cmd`, `powershell`, `terminal`, `Terminal`)를 가로채어 `forbidden_files` 또는 `allowed_write_globs` 외부 경로를 대상으로 하는 쓰기 우회 시도(`>`, `>>`, `sed -i`, `rm`, `mv`, `cp`, `tee`, `Set-Content`, `Out-File`, `python open` 패턴)를 차단합니다.
3. **3계층 (OS 읽기 전용 잠금):** `git config core.fileMode false`와 결합하여 `forbidden_files`에 파일시스템 권한(`chmod a-w`)을 적용합니다(OS 권한은 Git에 보이지 않으므로 깨끗한 상태 유지).
4. **동적 `Scope Escalation` 프로토콜:** stdin `PreToolUse` 훅이 변경을 거부하면(`record_escalation=True`), `record_scope_escalation()`이 `<worktree>/.tmp/scope-escalation.json`에 요청을 기록합니다. `verify-wave` 시점에 `check_scope_escalations()`가 대기 중인 요청을 수집하고, `defer_escalated_task()`가 요청된 파일을 **TaskNode**의 **Write Surface**에 추가한 뒤(`ESCALATED_DEFERRED`), 현재 **Wave**에서 에스컬레이션된 작업을 제거하고 `BSPWaveScheduler.reschedule_remaining_waves()`를 통해 남은 작업을 재스케줄링하며 `.parallel/escalations.json`에 감사 이력을 영구 저장합니다.
5. **검증 게이트 (`verify_wave`):** 병합 전에 `git diff $(git merge-base HEAD HEAD_track)...HEAD`를 검사하는 다중 커밋 감사를 수행합니다.

### 4.7. `Wave Abort` 및 `LIFO Wave Rollback` 엔진

- **`abort-wave --wave K` (**Wave Abort**):** 기본 `fixed_slots=True`에서는 `master`를 건드리지 않고 **Track Slot** 브랜치(`parallel/track-*`)를 저장소 `HEAD`로 제자리 리셋합니다; `--dynamic-worktrees` 사용 시에는 임시 디렉터리를 제거하고 `parallel/wave-*` 브랜치를 삭제합니다. 오래된 `.parallel/wave-plan.json` 및 `.parallel/barrier-feedback-*.json`을 정리합니다.
- **`rollback-wave --wave K [--save-backup]` (**LIFO Wave Rollback**):**
  - `.parallel/state.json`에 대해 엄격히 LIFO 순서를 강제합니다(가장 최근에 병합된 **Wave**만 되돌릴 수 있으며, 그 외에는 `LIFORollbackViolationError` 발생).
  - 불변 **Safety Backup Branch** `backup/wave-<K>-before-rollback-<timestamp>`를 생성합니다.
  - `master`를 병합 이전 커밋(`--to-commit` 또는 기록된 `pre_merge_head`)으로 원자적으로 리셋합니다.
  - 6개 모든 **Kit Adapter** 구현에 걸쳐 **TaskStatus**(`reset_tasks_status`)를 다형적으로 되돌리고 웨이브 산출물을 정리합니다(`cleanup_wave_artifacts`).

### 4.8. `Pre-Merge AST Diff Gate`, `Checkpoint Quality Gate` 및 `Partial Barrier Merge`

- **범용 게이트 해석기 (`resolve_checkpoint_gates`):**
  1. *우선순위 1:* `.parallel-config.json` (`checkpoint_gates: [...]`).
  2. *우선순위 2:* `pyproject.toml` (`[tool.sdd-parallel].checkpoint_gates`).
  3. *우선순위 3:* 자동 스택 감지(Python `pytest/ruff/mypy`, Node/TS `npm test`, Rust `cargo test`, Go `go test ./...`).
- **빈 테스트 스위트 내성 (`_is_no_tests_collected`):** pytest 종료 코드 5(`NO_TESTS_COLLECTED`) 또는 `"no test files found"`는 `--strict-gates`가 활성화되지 않는 한 병합을 실패시키지 않습니다.
- **Pre-Merge AST Diff Gate (`ast_diff_gate.py`):** `git merge` 전에 `>= 2`개의 활성 **Track Slot** 디렉터리에 대해 `WorktreeManager.verify_wave()` 내부에서 실행됩니다. 가상 트랙 간 임포트 순환(Tarjan SCC, 클래스 G), `merge-base` 대비 시그니처/기본값/상수 드리프트(클래스 A/B), 정규화된 AST 슁글을 통한 중복 신규 헬퍼 함수(Jaccard $\ge 0.75$, 클래스 F) 및 동시 의존성 매니페스트/락파일 편집(클래스 H)을 감지합니다. AST `ERROR` 발견 시마다 `verify_wave()`는 **무조건** `_record_track_barrier_nack()`을 호출하여 **Safety Backup Branch**를 생성하고 **Barrier Feedback**(`.parallel/barrier-feedback-<story_id>.json` 및 `<worktree>/.tmp/barrier-feedback.json`)을 방출합니다; `--defer-ast-violations`를 전달하면 추가로 `defer_escalated_task()`를 통해 위반 **WaveTrack**을 후속 **Wave**로 재스케줄링하고 `.parallel/escalations.json`에 기록합니다.
- **Partial Barrier Merge (기본값) 및 엄격한 원자적 롤백 (`--no-partial-merge`):** CLI `sdd-parallel merge --wave K`는 기본적으로 `partial_merge=True`(`_track_merge_priority()`를 통해 **TaskStructuralSignals** 중심성 순으로 정렬)를 사용합니다: 정상적인 **Track Branch** 커밋은 깨끗한 `master`에 점진적으로 반영되며, 충돌하거나 게이트에 실패한 **WaveTrack** 단위는 결정론적 **Culprit Isolation**(`_isolate_culprit_tracks_sequentially()`)을 통해 격리되고 **Safety Backup Branch**(`backup/wave-<K>-<track>-failed-<ts>`)에 보존되며 **Barrier Feedback**으로 기록된 뒤 `BSPWaveScheduler.reschedule_remaining_waves()`로 재스케줄링됩니다. `--no-partial-merge`를 전달하면 엄격한 전부 아니면 전무(all-or-nothing) 트랜잭션 롤백(`git merge --abort` + `git reset --hard pre_merge_head`)이 강제됩니다.

### 4.9. 독립형 오프라인 Merge-Bomb 데모 (`sdd-parallel demo`)

자율 명령어 `sdd-parallel demo [--kit {bmad,spec-kit,gsd,openspec,beads,custom,all}] [--stage {1,2,3,4}] [--keep-temp]`는 임시 저장소를 생성하고 LLM 키나 네트워크 접근 없이 오프라인에서 핵심 계획, 격리, **AST Registry Merger** 및 라이브 **Checkpoint Quality Gate** 실행을 검증합니다(키트당 `< 5s`):
1. AST `FileRole` 분류(`SPINE`, `ADDITIVE_REGISTRY`, `STANDARD`).
2. 머지 폭탄을 방지하는 **Type-2 Collision** 감지($W_{1-2} \cap I_{2-1} \neq \emptyset$).
3. 고정 **Track Slot** 프로비저닝, **Scope Guard** 강제 및 깨끗한 Git 상태 검증.
4. **Barrier Checkpoint** 병합 및 단조 3-way **Status Tracker** 조정.
5. `--kit all`은 `5/5 SDD KITS VERIFIED` 요약과 함께 5개 내장 키트(`bmad`, `spec-kit`, `gsd`, `openspec`, `beads`)에 걸친 순차 검증을 실행하며, `--kit custom`은 합성 **CustomManifestAdapter** 시나리오를 독립적으로 검증합니다. `--stage 1..4`는 Callout-First 레이아웃으로 개별 단계를 실행합니다.

### 4.10. 전체 CLI 명령어 및 플래그 레퍼런스

| 명령어 | 용도 | 주요 플래그 및 옵션 |
| :--- | :--- | :--- |
| `plan` | 충돌 DAG를 계산하고 **WavePlan** 생성 | `--repo <path>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--plan-source <auto\|plan\|specs>`, `--include-done`, `--dry-run`, `--output-dir <path>`, `--routing-file <path>` |
| `prepare` | Wave K를 위한 **Track Slot** 디렉터리 및 **LockManifest** 파일 프로비저닝 | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--antigravity-layout`, `--dynamic-worktrees`, `--headless`, `--dry-run`, `--routing-file <path>` |
| `claim-track` | 외부 워크트리에 **LockManifest** 및 **Track Context** 연결 | `--repo <path>`, `--wave <K>`, `--track <id>`, `--worktree <path>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--headless` |
| `run-guide` | Wave K용 포맷된 **Two-Stage Assisted** 운영자 가이드 표시 | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--antigravity-layout`, `--dynamic-worktrees`, `--routing-file <path>` |
| `verify-wave` | diff, **LockManifest** 준수, **Scope Escalation**, **Pre-Merge AST Diff Gate** 및 **Run Manifest** 감사 | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--defer-ast-violations`, `--dynamic-worktrees` |
| `merge` | **AST Registry Merger**, **Monotonic Status Merger**, **Checkpoint Quality Gate**, **Partial Barrier Merge** 및 **Run Manifest**를 포함한 **Barrier Checkpoint** 병합 | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--strict-gates`, `--skip-gates`, `--partial-merge` / `--no-partial-merge`, `--cleanup`, `--dry-run`, `--dynamic-worktrees` |
| `merge-status` | 독립형 다형적 **Monotonic Status Merger** (`sprint-status.yaml`, `tasks.md`, `issues.jsonl`) | `--base <file>`, `--ours <file>`, `--theirs <file>`, `--out <file>` |
| `check-lock` | 활성 **Scope Guard** 훅을 통해 파일 수정 권한 검사 | `--file <path>`, `--tool <name>` (`indent=2`로 포맷된 JSON 출력) |
| `install-plugin` | 포터블 Antigravity 플러그인 패키징 및 설치 | `--target-dir <path>` (기본값 `~/.gemini/config/plugins/sdd-parallel`) |
| `init-custom` | `.parallel/custom-kit.yaml`을 생성하는 온보딩 마법사 | `--repo <path>`, `--specs-dir <dir>`, `--format <markdown\|yaml>`, `--test-cmd <cmd>`, `--non-interactive`, `--dry-run` |
| `autopilot` | Wave K용 Depth-0 **WaveRunner** 명령어 생성 또는 실행 | `--repo <path>`, `--wave <K>`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--harness <antigravity\|claude-code\|codex>`, `--antigravity-layout`, `--execute`, `--routing-file <path>`, `--timeout <sec>`, `--auto-merge`, `--policy <single-shot\|cyclic-review>`, `--max-iterations <N>` |
| `abort-wave` | 병합 전 **Wave Abort** 실행; 고정 슬롯을 `HEAD`로 리셋(또는 동적 브랜치 삭제) | `--repo <path>`, `--wave <K>`, `--dynamic-worktrees` |
| `rollback-wave` | **Safety Backup Branch**와 함께 통합된 웨이브의 원자적 **LIFO Wave Rollback** 실행 | `--repo <path>`, `--wave <K>`, `--to-commit <hash>`, `--save-backup` / `--no-backup`, `--kit <auto\|kit>`, `--dynamic-worktrees` |
| `demo` | 독립형 오프라인 Merge-Bomb 데모 실행(키트당 `< 5s`) | `--kit <bmad\|spec-kit\|gsd\|openspec\|beads\|custom\|all>`, `--stage <1\|2\|3\|4>`, `--keep-temp`, `--scaffold-only`, `--output-dir <path>` |
| `bench` | Git 이력 또는 데모에서 정적 **TaskNode** 충돌 모델 대비 회고적 백테스트 실행 | `--repo <path>`, `--since <rev>`, `--until <rev>`, `--demo`, `--max-tracks <K>`, `--kit <auto\|kit>`, `--format <text\|json>`, `--output-file <path>` |
| `inspect` | 독립형 오프라인 HTML Wave Inspector 생성 및 보기 | `--repo <path>`, `--plan <path>`, `--output <path>`, `--open`, `--kit <auto\|kit>` |

### 4.11. 좁은 허리 외부 포트, `TaskStructuralSignals` 및 `Run Manifest` (ADR-0009)

`ADR-0009`에 따라 `sdd-parallel`은 결정론적 코어와 외부 라우팅 또는 관측성 시스템 간에 엄격한 좁은 허리(narrow-waist) 경계를 강제합니다:
1. **코어 내 Zero LLM 및 Zero FinOps 비대화:** 코어에는 모델 가격표, USD 토큰 비용 공식 또는 원격 측정 네트워크 클라이언트가 포함되지 않습니다. 외부 관측성 시스템은 네이티브 하네스 트랜스크립트를 독립적으로 소비하고 **Run Manifest**를 통해 이를 상관관계 연결합니다.
2. **송신 `TaskStructuralSignals`:** `wave-plan.json`의 각 **TaskNode**는 `BSPWaveScheduler.compute_structural_signals()`가 계산한 결정론적 정적 복잡도 메트릭(`files_count`, `max_fan_in`, `touches_spine`, `ast_loc`, `conflict_degree`)을 내보내며, 외부 라우팅 시스템이 이를 사용하여 스케줄링 또는 모델 선택을 계산합니다.
3. **수신 `Routing Override` (`--routing-file`):** 외부 라우팅 시스템이나 운영자는 `--routing-file <routing-overrides.json>`을 통해 **TaskNode**별 `(effort, model, execution_mode)` 재정의를 제공하며, 이는 `load_routing_overrides()`로 로드 및 검증되고 `apply_routing_overrides()`를 통해 적용되어 코어에 ML 라우터를 내장하지 않고도 기본 **EffortTier** 폴백을 대체합니다.
4. **송신 `Run Manifest`:** `verify-wave`, `merge` 및 `autopilot --execute` 시점에(**Track Slot** 리셋 직전에) `harvest_wave_manifest()`가 `.parallel/wave-<K>-manifest.json` 및 `.parallel/run-manifest.json`을 기록하여 커밋 SHA, 변경된 파일, 예방된 **ConflictEdge** 항목(`PreventedConflictEntry`) 및 **Track Worker** 러너 세션 메타데이터(`session_id`, 타임스탬프, 지속 시간)를 캡처합니다.

### 4.12. Depth-0 `WaveRunner` 및 `TrackExecutionPolicy` 서브시스템 (`src/sdd_parallel/runner.py`)

`sdd-parallel autopilot --execute`가 호출되면 실행은 `WaveRunner`(`src/sdd_parallel/runner.py`)를 통해 라우팅됩니다:
1. **하네스 사전 비행 및 동시 실행:** `WaveRunner.run_wave()`는(커스텀 `invoker`가 주입되지 않은 경우) 대상 하네스 CLI(`agy`, `claude` 또는 `codex`)가 `PATH`에 있는지 확인하고, **WaveTrack**별로 `TrackExecutionContext`(Claude Code용 `CLAUDE_CODE_SUBAGENT_EFFORT` 포함)를 구성한 뒤, 전역 배리어까지 `ThreadPoolExecutor`를 통해 트랙들을 동시 실행합니다.
2. **프로세스 트리 타임아웃 강제 (`_run_harness_subprocess`):** 모든 서브프로세스는 격리된 프로세스 그룹(Windows에서는 `CREATE_NEW_PROCESS_GROUP`, POSIX에서는 `start_new_session=True`)에서 실행됩니다. `timeout_seconds`가 만료되면 전체 프로세스 트리가 종료되고(Windows에서는 `taskkill /F /T /PID`, POSIX에서는 `os.killpg(..., SIGKILL)`), 종료 코드 `124`와 함께 상태 `"TIMED_OUT"`을 반환합니다.
3. **세션 상관관계 산출물 (`.tmp/runner-session.json`):** 두 정책 모두 각 **Track Slot** 내부에 `.tmp/runner-session.json`(`session_id`, `harness`, `started_at`, `finished_at`, `duration_seconds`, `exit_code`, `policy`, `iterations_used`)을 기록하며, `harvest_wave_manifest()`가 이를 **Run Manifest**로 수집합니다.
4. **플러그 가능한 `TrackExecutionPolicy` 구현:**
   - `SingleShotExecutionPolicy` (`--policy single-shot`, 기본값): **Routing Override** 모델 또는 `AutopilotLauncher.resolve_model_for_effort()`를 사용하여 `_create_default_invoker`(`agy -p`, `claude -p` 또는 `codex exec`)를 통해 **Track Worker**를 한 번 호출합니다.
   - `BoundedCyclicReviewPolicy` (`--policy cyclic-review`): `max_iterations` 및 `max_preflight_bounces`(사전 비행 명령 실패 시 예산 미차감 재시도)로 제한되는 반복적 `PreFlightGate -> Executor <-> Reviewer` 수렴 루프를 구현하며, `IterationDirective`와 `ReviewVerdict`를 사용하고 `"WHACK_A_MOLE"` / `"ADDITIVE_BLOAT"` 발산 시 `"SUBTRACTIVE"` 모드로 전환하며 예산 소진 시 `.tmp/exhaustion-triage.json`을 기록합니다. `reviewer_fn`이 `None`인 경우(CLI 리뷰어 연결이 아직 구성되지 않은 경우) fail-closed로 실패합니다.
5. **자동 병합 통합 (`--auto-merge`):** **Run Manifest**를 수집한 후, `WaveRunner.run_wave(..., auto_merge=True)`는 `verify_wave()` 및 `merge_wave(..., partial_merge=partial_merge)`를 실행하여 `merged_tracks`, `rejected_tracks` 및 `backup_branches`를 포함한 `WaveRunSummary`를 반환합니다.

---

## 5. Google Antigravity 및 AI 에이전트의 병렬 웨이브 실행 모델

Google Antigravity와 같은 최신 플랫폼은 최대 10단계의 서브에이전트 중첩을 지원하지만, 서브에이전트 API는 결정론적인 **Track Slot** 디렉터리 바인딩(`cwd`)을 제공하지 않으며 오케스트레이터 컨텍스트 창을 비대화시킵니다. **Track Worker** 프로세스를 **격리된 `Track Slot` 디렉터리 내부의 독립적인 `Depth 0` 프로세스**로 실행하면 내부 **SDD Kit** 워크플로우를 위한 전체 서브에이전트 깊이 예산을 보존하면서도 100% 하네스 독립성을 유지할 수 있습니다. 두 가지 지원 운영 모델이 이 아키텍처를 구현합니다:

### 5.1. 모드 A: `Two-Stage Assisted & Interactive Checkpoints` (권장 기본값)

대화형 체크포인트를 갖춘 Human-in-the-loop 어시스티드 워크플로우:
1. **체크포인트 1 (계획 확인):** 오케스트레이터가 **WavePlan**을 구축하고 **WaveTrack** 배정을 표시한 뒤 운영자에게 승인을 요청합니다.
2. **체크포인트 2 (트랙 실행):**
   - 오케스트레이터가 영구 **Track Slot** 디렉터리 `track-a`, `track-b`, ..., `track-<id>`($K = \text{max\_tracks}$)를 프로비저닝하고 `sdd-parallel run-guide`를 생성합니다.
   - 운영자는 Antigravity IDE / Desktop v2에서 활성 슬롯을 열고 `Depth 0`에서 네이티브 **Track Worker** 명령어를 트리거합니다:
     - **GitHub Spec Kit:** `/speckit.implement <task-id>`
     - **GSD:** `/gsd-execute-phase <phase-num>`
     - **OpenSpec:** `/openspec-apply <task-id>`
     - **Beads:** `bd update <task-id> --status in-progress`
     - **BMAD:** `/bmad-build <task-id>`
     - **Custom SDD Manifest:** 구성된 `worker_command` 템플릿(기본값 `/custom-implement <task-id>`)
   - 영구 **Track Slot** 디렉터리는 디렉터리 오염($O(1)$ 공간 점유)을 방지하고 `Missing Folder` UI 오류를 제거합니다.
3. **체크포인트 3 (`Barrier Checkpoint`):** 오케스트레이터 세션에서 `sdd-parallel merge --wave K --cleanup`이 **Track Branch** 커밋을 통합하고, **LockManifest**를 검증하며, **Checkpoint Quality Gate** 검사를 실행하고, **Status Tracker** 파일을 조정합니다.

### 5.2. 모드 B: `Multi-Window Autopilot` (목표 자동화)

수동 CLI 입력이 없는 자동화된 오케스트레이션:
1. 오케스트레이터가 영구 **Track Slot** 워크트리(`track-<id>`)를 프로비저닝합니다.
2. `AutopilotLauncher`(`src/sdd_parallel/autopilot.py`)가 **Routing Override** 선택 또는 기본 **EffortTier**(`high` / `medium` / `low`)를 사용하여 대상 하네스(`antigravity`, `claude-code`, `codex`)용 실행 명령어를 구성합니다.
3. `--execute`와 함께 사용하면 `WaveRunner`(`src/sdd_parallel/runner.py`)가 **Track Slot** 디렉터리 전반에서 구성된 `TrackExecutionPolicy`를 동시 실행하고, `.tmp/runner-session.json` 및 **Run Manifest** 사실을 수집하며, 선택적으로 `--auto-merge`를 실행합니다.

### 5.3. 모드 C: `In-Session Flat Dispatch` (사용 중단 / 비상 대체 전용)

단일 채팅 세션 내에서 서브에이전트를 디스패치하는 방식은 **사용 중단 / 대체 전용(DEPRECATED / FALLBACK ONLY)**입니다. 이는 다중 창 IDE나 외부 CLI 실행이 불가능한 제한된 환경에만 엄격히 예약되며, **Track Slot** 디렉터리 격리(`CWD`)의 부재와 장기 실행 부모 세션에서의 컨텍스트 창 고갈을 감수합니다.

---

## 6. 도메인-구현 매핑

[GLOSSARY.md](GLOSSARY.md)에 정의된 모든 정규 용어는 코드 심볼, 런타임 산출물 또는 예정된 Epoch II 명세에 결정론적으로 매핑됩니다:

| # | 정규 용어 | 모듈 / 심볼 | 디스크 산출물 / 와이어 / CLI | 상태 |
| :-: | :--- | :--- | :--- | :---: |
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
| 12 | **Spine Bucket** | `models.py` (`DEFAULT_SPINE_BUCKET_GLOBS`, `extract_spine_bucket`); `scheduler.py` (`build_edges`) | 글롭 `**/migrations/**`, `**/versions/**`, `docs/adr/**`; `edges[].conflict_type == "spine_order"` | `Implemented` |
| 13 | **Additive Registry** | `models.py` (`FileRole.ADDITIVE_REGISTRY`); `ast_scanner.py` (`_is_registry_decorator`); `registry_merger.py` (`is_python_registry_candidate`) | `wave-plan.json` (`additive_registries`), `.parallel-lock.json` (`additive_shared_files`) | `Implemented` |
| 14 | **Standard Module** | `models.py` (`FileRole.STANDARD`); `ast_scanner.py` (`classify_file`, `_is_test_path`) | `wave-plan.json` (`exclusive_write_files`) | `Implemented` |
| 15 | **Intra-File Function Isolation** | `models.py` (`shared_function_notes`); `ast_scanner.py` (`are_functions_isolated`, `UNRESOLVED_CALL`); `scheduler.py` (`_has_isolated_function_scope`) | `wave-plan.json` (`function_scope_notes`), `.tmp/track-context.md` | `Implemented` |
| 16 | **Symbol Linking** | `ast_scanner.py` (`get_symbol_definitions`, `resolve_symbols_in_text`, `link_task_symbols`, `link_tasks`); `cli.py` (`_compute_repo_plan`) | `wave-plan.json`에서 `(비어 있을 때) write_files` 또는 `impact_files` 보강 | `Implemented` |
| 17 | **Impact Radius** | `models.py` (`TaskNode.impact_files`); `crg_sidecar.py` (`CRGSidecarAdapter.compute_impact_files`); `ast_scanner.py` (`get_importers`) | `.code-review-graph/graph.db` (SQLite WAL), `wave-plan.json` (`impact_files`) | `Implemented` |
| 18 | **Namespace Token** | `models.py` (`TaskNode.namespace_tokens`, `ConflictType.NAMESPACE_COLLISION`); `ast_scanner.py` (`extract_namespace_tokens`) | `wave-plan.json` (`ns:ENV:*`, `ns:CLI:*`, `ns:ROUTE:*`) | `Implemented` |
| 19 | **Type-1 Collision** | `models.py` (`ConflictType.DIRECT_COLLISION`); `scheduler.py` (`build_edges`); `manifest.py` (`extract_prevented_conflicts`) | `wave-plan.json` (`direct_collision`), `.parallel/wave-inspector.html` | `Implemented` |
| 20 | **Type-2 Collision** | `scheduler.py` (`build_edges` A/C/D); `worktree.py` (`compute_track_port` E); `ast_diff_gate.py` (A/B/F/G/H); `benchmark.py` (A–H) | `wave-plan.json`, CLI `plan`, `verify-wave`, `bench --demo`, `demo` | `Implemented` *(Epoch II에서 B/E/F 예측)* |
| 21 | **ConflictEdge** | `models.py` (`ConflictEdge`, `ConflictType`); `scheduler.py` (`build_edges`) | `wave-plan.json` (`edges[]`), `.parallel/wave-<K>-manifest.json` | `Implemented` |
| 22 | **Wave 0** | `models.py` (`WavePlan.wave_zero_blockers`); `SDDAdapterProtocol.check_wave_zero_blockers`; `cli.py` (`plan`, `prepare`) | `wave-plan.json` (`wave_zero_blockers[]`), `execution-plan-parallel.md` | `Implemented` |
| 23 | **WavePlan** | `models.py` (`WavePlan`); `scheduler.py` (`BSPWaveScheduler.schedule`, `reschedule_remaining_waves`); `inspector.py` (`inspect_plan`) | `.parallel/wave-plan.json`, `execution-plan-parallel.md`, `.parallel/wave-inspector.html`; CLI `plan`, `inspect` | `Implemented` |
| 24 | **Wave** | `models.py` (`Wave`); `worktree.py` (`prepare_wave`, `verify_wave`, `merge_wave`); `runner.py` (`WaveRunner.run_wave`) | `wave-plan.json` (`waves[]`), CLI `--wave <K>` | `Implemented` |
| 25 | **WaveTrack** | `models.py` (`WaveTrack`); `scheduler.py` (`schedule`, `reschedule_remaining_waves`) | `wave-plan.json` (`waves[].tracks[]`), CLI `claim-track --track` | `Implemented` |
| 26 | **Track Slot** | `worktree.py` (`WorktreeManager`, `worktree_path_for_track`, `_reset_worktree_slot`, `sync_environment`) | `.worktrees/track-<id>` (기본값) 또는 `~/.gemini/antigravity/worktrees/<Project>/track-<id>` (`--antigravity-layout`); CLI `prepare`, `claim-track` | `Implemented` |
| 27 | **Track Branch** | `worktree.py` (`branch_name_for_track`, `_merge_single_track_branch`); `manifest.py` (`TrackManifestEntry.branch`) | Git 브랜치 `parallel/track-<id>` (또는 `--dynamic-worktrees` 사용 시 `parallel/wave-<K>-track-<id>`) | `Implemented` |
| 28 | **Track Worker** | `autopilot.py` (`AutopilotLauncher`); `runner.py` (`WaveRunner`, `_create_default_invoker`, `SingleShotExecutionPolicy`); `cli.py` (`run-guide`, `autopilot`) | Depth-0 CLI (`agy -p`, `claude -p`, `codex exec`), `<worktree>/.tmp/runner-session.json` | `Implemented` |
| 29 | **Track Context** | `worktree.py` (`render_track_context_md`, `inject_track_boundary`) | `<worktree>/.tmp/track-context.md`, `<worktree>/ACTIVE_TRACK.md` (`info/exclude`에 포함) | `Implemented` |
| 30 | **LockManifest** | `models.py` (`LockManifest`); `worktree.py` (`build_lock_manifest`, `compute_track_port`); `hooks/blast_radius_guard.py` (`find_lock_manifest`) | `<worktree>/.parallel-lock.json` (`info/exclude`에 포함), CLI `check-lock` | `Implemented` |
| 31 | **Scope Guard** | `hooks/blast_radius_guard.py` (`HookDecision`, `evaluate_tool_access`, `_evaluate_command_access`); `worktree.py` (`_apply_os_readonly_locks`); `plugin_installer.py` (`configure_claude_settings`) | `hooks.json` (`PreToolUse`), `.claude/settings.local.json`, OS `chmod a-w`; CLI `check-lock`, `install-plugin` | `Implemented` |
| 32 | **Scope Escalation** | `hooks/blast_radius_guard.py` (`record_scope_escalation`); `worktree.py` (`check_scope_escalations`, `defer_escalated_task`); `models.py` (`TaskStatus.ESCALATED_DEFERRED`) | `<worktree>/.tmp/scope-escalation.json`, `.parallel/escalations.json`, 재스케줄링된 `wave-plan.json` | `Implemented` |
| 33 | **Barrier Checkpoint** | `worktree.py` (`verify_wave`, `merge_wave`, `_apply_adapter_state_on_merge`); `runner.py` (`run_wave(..., auto_merge=True)`) | `.parallel/state.json`, CLI `verify-wave`, `merge`, `autopilot --execute --auto-merge` | `Implemented` |
| 34 | **Pre-Merge AST Diff Gate** | `ast_diff_gate.py` (`run_pre_merge_ast_diff_gate`, `check_virtual_import_cycles`, `check_signature_and_default_drift`, `check_divergent_helper_duplication`, `check_dependency_manifest_collision`) | CLI `verify-wave [--defer-ast-violations]` | `Implemented` |
| 35 | **Checkpoint Quality Gate** | `models.py` (`Wave.checkpoint_gates`); `worktree.py` (`resolve_checkpoint_gates`, `_run_checkpoint_gates`) | `.parallel-config.json` / `pyproject.toml` (`checkpoint_gates`), 스택 자동 감지; CLI `merge [--skip-gates \| --strict-gates]` | `Implemented` |
| 36 | **Monotonic Status Merger** | `status_merger.py` (`get_status_merger`, `merge_sprint_status_yaml`, `merge_markdown_task_checklists`, `merge_beads_issues_jsonl`, `merge_markdown_ticket_status`) | `merge` 내 **Status Tracker** 3-way 병합; CLI `merge-status` | `Implemented` |
| 37 | **AST Registry Merger** | `registry_merger.py` (`is_python_registry_candidate`, `merge_python_additive_registry`) | Python `ADDITIVE_REGISTRY` (`__init__.py`, `cli.py`, `*/mcp/server.py`)에 대해 `merge`에서 호출 | `Implemented` |
| 38 | **Partial Barrier Merge** | `worktree.py` (`PartialMergeOutcome`, `merge_wave`, `last_merge_outcome`); `runner.py` (`WaveRunSummary.partial_merge_used`) | `.parallel-config.json` (`partial_merge`), CLI `merge [--partial-merge \| --no-partial-merge]` | `Implemented` |
| 39 | **Culprit Isolation** | `worktree.py` (`WorktreeManager._isolate_culprit_tracks_sequentially`) | `merge` (`partial_merge=True`)에서 `checkpoint_gates` 실패 시 자동 호출 | `Implemented` |
| 40 | **Barrier Feedback** | `models.py` (`BarrierFeedback`); `worktree.py` (`_save_barrier_feedback`, `load_barrier_feedback`, `_record_track_barrier_nack`) | `.parallel/barrier-feedback-<story_id>.json`, `<worktree>/.tmp/barrier-feedback.json`, `.tmp/track-context.md`에 주입 | `Implemented` |
| 41 | **Safety Backup Branch** | `worktree.py` (`_preserve_failed_track_branch`, `WorktreeRollbackManager.rollback_wave`) | Git 브랜치 `backup/wave-<K>-<track>-failed-<ts>` 및 `backup/wave-<K>-before-rollback-<ts>` | `Implemented` |
| 42 | **Wave Abort** | `worktree.py` (`WorktreeManager.abort_wave`, `WorktreeRollbackManager.abort_wave`); `cli.py` (`abort-wave`) | `parallel/track-*`를 `HEAD`로 리셋, `wave-plan.json` & `barrier-feedback-*.json` 정리; CLI `abort-wave` | `Implemented` |
| 43 | **LIFO Wave Rollback** | `worktree.py` (`LIFORollbackViolationError`, `rollback_wave`, `read_parallel_state`); `SDDAdapterProtocol.reset_tasks_status` | `.parallel/state.json`, `backup/wave-<K>-before-rollback-<ts>`; CLI `rollback-wave` | `Implemented` |
| 44 | **EffortTier** | `models.py` (`EffortTier`); `autopilot.py` (`_MODEL_MAP`, `resolve_model_for_effort`) | `wave-plan.json` (`effort`), `--effort` / `CLAUDE_CODE_SUBAGENT_EFFORT` | `Implemented` |
| 45 | **TaskStructuralSignals** | `models.py` (`TaskStructuralSignals`); `scheduler.py` (`compute_structural_signals`); `worktree.py` (`_track_merge_priority`) | `wave-plan.json` (`tasks[].structural_signals`) | `Implemented` |
| 46 | **Routing Override** | `models.py` (`RoutingOverride`); `manifest.py` (`load_routing_overrides`, `apply_routing_overrides`); `cli.py` (`--routing-file`) | 외부 JSON `routing-overrides.json`; `plan`, `prepare`, `run-guide`, `autopilot`에서 CLI `--routing-file` | `Implemented` |
| 47 | **TaskIntentVector** | *예정:* `TaskIntentVector` 계약 | *예정:* `wave-plan.json` (`intent_vector`), CLI `--intent-file`, `--extractor` | `Planned (Epoch II)` |
| 48 | **Intent Collision Classifier** | *예정:* `IntentCollisionClassifier`, `ConflictType.INTENT_COLLISION` | *예정:* `predictions.json`, `wave-plan.json` 내 `intent_collision` 간선 | `Planned (Epoch II)` |
| 49 | **Bounded Cyclic Review** | `runner.py` (`BoundedCyclicReviewPolicy`, `IterationDirective`, `ReviewVerdict`) | `.tmp/exhaustion-triage.json`, CLI `autopilot --policy cyclic-review --max-iterations` *(CLI 리뷰어 연결 예정)* | `Implemented (Core) / Planned (CLI Wiring)` |
| 50 | **Run Manifest** | `manifest.py` (`WaveRunManifest`, `TrackManifestEntry`, `harvest_wave_manifest`, `save_wave_manifest`) | `.parallel/wave-<K>-manifest.json`, `.parallel/run-manifest.json`; `verify-wave`, `merge`, `autopilot --execute`에서 방출 | `Implemented` |
