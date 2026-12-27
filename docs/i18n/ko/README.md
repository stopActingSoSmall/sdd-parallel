> **보관된 번역본.** 최신 버전은 [English README](../../../README.md)를 참고하세요.

<p align="center">
  <img src="../../assets/hero-banner.png" width="100%" alt="SDD-Parallel — 결정론적 병렬 AI 에이전트 오케스트레이터">
</p>

<p align="center">
  <a href="https://github.com/stopActingSoSmall/sdd-parallel/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/stopActingSoSmall/sdd-parallel/ci.yml?branch=master&style=flat-square&label=CI" alt="CI"></a>
  <a href="https://github.com/stopActingSoSmall/sdd-parallel/actions/workflows/harness-integration.yml"><img src="https://img.shields.io/github/actions/workflow/status/stopActingSoSmall/sdd-parallel/harness-integration.yml?branch=master&style=flat-square&label=Harness%20E2E" alt="Harness E2E"></a>
  <a href="https://pypi.org/project/sdd-parallel/"><img src="https://img.shields.io/pypi/v/sdd-parallel?style=flat-square&color=0EA5E9" alt="PyPI version"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.11%2B-3776AB?style=flat-square" alt="Python 3.11+"></a>
  <a href="../../../LICENSE"><img src="https://img.shields.io/badge/license-MIT-F59E0B?style=flat-square" alt="License: MIT"></a>
  <a href="#-5초-만에-체험하기-api-키-불필요-주석이-포함된-안내"><img src="https://img.shields.io/badge/demo-offline%20%3C5s-10B981?style=flat-square" alt="5초 미만 오프라인 데모"></a>
  <br>
  <a href="#-기존-개발-스택에-즉시-통합-종속성-없음"><img src="https://img.shields.io/badge/harnesses-Claude%20Code%20%7C%20Codex%20%7C%20Antigravity%20%7C%20%2B%20Worktree%2FMCP-7C3AED?style=flat-square" alt="Claude Code, Codex, Antigravity, Worktree/MCP 지원"></a>
  <a href="#-실제-sdd-프로젝트-디렉토리-구조-도입-전후-비교"><img src="https://img.shields.io/badge/SDD%20kits-Spec%20Kit%20%7C%20BMAD%20%7C%20GSD%20%7C%20OpenSpec%20%7C%20Beads-0EA5E9?style=flat-square" alt="지원 SDD 키트: Spec Kit, BMAD, GSD, OpenSpec, Beads"></a>
</p>

<p align="center">
  <b>🌐 언어:</b>
  <a href="../../../README.md">English</a> |
  <a href="../es/README.md">Español</a> |
  <a href="../pt-BR/README.md">Português (BR)</a> |
  <a href="../ja/README.md">日本語</a> |
  <b>한국어</b> |
  <a href="../zh-CN/README.md">简体中文</a> |
  <a href="../ru/README.md">Русский</a>
</p>

<p align="center">
  <a href="#-5초-만에-체험하기-api-키-불필요-주석이-포함된-안내">빠른 데모</a> ·
  <a href="#-왜-이것이-필요한가-쉽게-풀어쓴-설명">도입 배경</a> ·
  <a href="#%EF%B8%8F-동작-원리-및-일상적인-4단계-워크플로우">동작 원리</a> ·
  <a href="#-실제-sdd-프로젝트-디렉토리-구조-도입-전후-비교">프로젝트 구조</a> ·
  <a href="#-기존-개발-스택에-즉시-통합-종속성-없음">지원 하네스</a> ·
  <a href="../../USER_GUIDE.md">User Guide (EN)</a> ·
  <a href="#%EF%B8%8F-전체-cli-명령어-레퍼런스">CLI</a> ·
  <a href="#-시스템-아키텍처-수학적-모델-및-상세-분석-문서">심층 분석</a>
</p>

> **병렬 AI 코딩 에이전트용 결정론적 웨이브 스케줄러 및 격리 worktree 샌드박스 — LLM 토큰을 쓰기 전에 침묵의 머지 폭탄을 방지합니다.**  
> `sdd-parallel`은 **Spec Kit / BMAD / GSD / OpenSpec / Beads** 백로그와 코딩 에이전트(**Claude Code**, **Codex**, **Antigravity**, 모든 worktree CLI) 사이에서 동작합니다.

https://github.com/stopActingSoSmall/sdd-parallel/releases/download/v0.1.0/sdd-parallel-explainer-ko.mp4

<p align="center"><em>🎬 <b>1080p 안내 영상</b> — 상단 <b>🌐 언어</b> 선택기에서 7개 언어 음성을 지원합니다.</em></p>

직접 체험하기: **[⚡ 온라인 Wave Inspector](https://stopactingsosmall.github.io/sdd-parallel/?video=ko)** (설치 없는 브라우저 데모) · **[📘 운영자 사용자 가이드 & Day-1 런북](../../USER_GUIDE.md)**.

---

## ⚡ 왜 이것이 필요한가? (쉽게 풀어쓴 설명)

<p align="center">
  <img src="../../assets/merge-bomb-anatomy.png" width="100%" alt="머지 폭탄 해부: 순차 실행 vs 단순 worktree vs sdd-parallel">
</p>

10~15개 명세/스토리가 쌓이면 팀은 두 가지 나쁜 선택에 놓입니다:
1. **에이전트 1개로 순차 실행** — 안전하지만 **6~8시간** 대기.
2. **단순 `git worktree`로 3~4개 병렬 실행** — 구현은 빠르지만 병합 시 충돌:
   - **제1종 충돌(직접):** 두 에이전트가 `sprint-status.yaml`, `STATE.md`, `cli.py`를 동시 수정 → `<<<<<<<` 충돌.
   - **제2종 충돌(시맨틱, 무음):** A가 `normalizer.py` 시그니처를 바꾸고 B는 `api.py`에서 구형 시그니처 호출. **Git 병합은 성공하지만 `main`이 깨집니다.**
   - **스코프 침범:** 에이전트가 작업 범위 밖의 공유 `schema.py`를 임의 수정.

**`sdd-parallel`은 토큰 소비 전에 이를 차단합니다:** AST와 호출 그래프를 스캔해 안전한 작업을 **웨이브(Wave)**로 묶고, 고정 슬롯(`track-a/b/c`)에 격리하며, 스코프 외 쓰기를 막고, 품질 게이트 뒤에서 병합합니다.

| 상황 | ❌ 순차 실행 | 💥 단순 `--worktree` | ✅ `sdd-parallel` |
| :--- | :--- | :--- | :--- |
| **12개 스토리 스프린트** | ~6–8시간 | ~2시간 코딩 + **~2시간 머지 복구** | **총 ~2.5시간 (2~3배 빠름)** |
| **숨겨진 API 충돌** | 느린 직렬화로 회피 | **`main` 손상** ($W_A \cap I_B \neq \emptyset$) | **사전 차단** (Wave 1 → 2 분할) |
| **공유 CLI / 라우터** | 직렬 접근 | 매 병합마다 Git 충돌 | **AST 3-way 병합을 통한 동시 실행** (`registry_merger.py` + fail-closed `Partial Barrier Merge`) |
| **상태 파일** | 순차 갱신 | 반복적 `<<<<<<<` 마커 | **단조 3-way 병합** (마커 0개) |
| **스코프 외 수정** | 프롬프트 경고 | `bash`/`sed`로 우회 | **차단** (`PreToolUse` + 터미널 가드 + `chmod a-w`) |
| **worktree 잔재** | 없음 | 방치된 15개 `task-*` 폴더 | **고정 재사용 슬롯** (`track-a/b/c`) |

*표기: $W$ = 수정 파일 집합(Write set); $I$ = 임포트/의존 파일 집합(Impact radius).*

---

## 🚀 5초 만에 체험하기 (API 키 불필요, 주석이 포함된 안내)

API 키, LLM 구독, 저장소 복제 불필요. [`uv`](https://docs.astral.sh/uv/)로 실행(또는 `pipx run sdd-parallel demo`):

```bash
uvx sdd-parallel demo --kit all   # 단일 키트: uvx sdd-parallel demo --kit spec-kit
```

실제 임시 Git 저장소(5개 작업, 6개 Python 모듈)를 스캐폴딩해 AST 분석, Scope Guard `DENY` 잠금 검증, 3-way AST 병합을 통한 `cli.py` 동시 수정 병합, 그리고 무충돌 3-way 상태 병합 + 라이브 스모크 체크포인트 게이트(`run_quality_gates=True`, 키트당 `< 5s`)를 실행합니다:

```text
================================================================
5/5 SDD KITS VERIFIED (BMAD, SPEC KIT, GSD, OPENSPEC, BEADS)
================================================================
Kit      | Merge-Bomb | Worktrees | Scope Guard | 3-Way Merge
----------------------------------------------------------------
bmad     | PASSED     | PASSED    | PASSED      | PASSED
spec-kit | PASSED     | PASSED    | PASSED      | PASSED
gsd      | PASSED     | PASSED    | PASSED      | PASSED
openspec | PASSED     | PASSED    | PASSED      | PASSED
beads    | PASSED     | PASSED    | PASSED      | PASSED
================================================================
```

<details>
<summary><b>🔍 펼쳐보기: 4단계 동작 해설 (<code>--kit spec-kit</code>) 및 샌드박스 모드</b></summary>

1. **`[Step 1/4]` AST 역할 분류:** `schema.py` → `spine`(직렬화); `cli.py` → `additive_registry`(추가 전용); `api.py`는 `normalizer.py`를 임포트.
2. **`[Step 2/4]` 제2종 머지 폭탄 감지:** `T002`(`normalizer.py`)와 `T004`(`api.py`) 모두 `[P]`가 붙어 있지만, `BSPWaveScheduler`가 $W(\text{T002}) \cap I(\text{T004}) \neq \emptyset$를 감지해 `T004`를 **Wave 2**로 미루고 `T002` + `T003`은 **Wave 1**에서 `cli.py`를 안전하게 공유합니다:
```text
Wave 1: [track-a: T002] [track-b: T003]  (normalizer.py + exporter.py + cli.py)
Wave 2: [track-a: T001] [track-b: T004]  (Wave 1 normalizer 이후)
Wave 3: [track-a: T005]                  (schema 배리어)
```
3. **`[Step 3/4]` 깨끗한 슬롯 & 스코프 가드:** 주입된 경계 파일(`ACTIVE_TRACK.md`, `.parallel-lock.json`, `.tmp/track-context.md`)은 `info/exclude`로 숨겨져(`Clean git status: True`), `track-a`가 `schema.py`를 건드리면 `DENY`를 반환합니다.
4. **`[Step 4/4]` 3-Way 병합 & 샌드박스:** 단조 체크박스 병합이 `tasks.md`의 `[ ] < [x]`를 **마커 0개**로 해결합니다. 전체 스냅샷은 [Dossier 07](../../dossier/07_STANDALONE_DEMO_AND_E2E_WALKTHROUGH.md)을 보거나 직접 샌드박스를 실행하세요:
```bash
uvx sdd-parallel demo --kit gsd --scaffold-only --output-dir ./sdd-sandbox
cd sdd-sandbox && sdd-parallel plan && sdd-parallel prepare --wave 1
```

</details>

---

## 🗺️ 동작 원리 및 일상적인 4단계 워크플로우

<p align="center">
  <img src="../../assets/how-it-works-pipeline.png" width="100%" alt="sdd-parallel 파이프라인: plan, prepare, 에이전트 실행, verify 및 merge">
</p>

`sdd-parallel`은 **Bulk Synchronous Parallel (BSP)** 모델을 따릅니다: 격리된 트랙이 교차 수정 없이 실행되고, 품질 게이트 병합 배리어에서 동기화됩니다.

**1. 최초 1회 설치** (`Python >= 3.11`, `Git >= 2.30`): `uv tool install sdd-parallel` (또는 `pipx install sdd-parallel`; `sdd-parallel` 및 `parallel-flow` 제공).

**2. 웨이브 실행:**

```bash
sdd-parallel plan                  # 1. 명세 + AST 스캔 및 웨이브 계획
sdd-parallel prepare --wave 1      # 2. 슬롯 프로비저닝 및 잠금 주입
sdd-parallel run-guide --wave 1    #    슬롯별 네이티브 명령어 출력
# 3. .worktrees/track-a, track-b, ... 에서 에이전트 실행
sdd-parallel verify-wave --wave 1  # 4. .parallel-lock.json 기준 diff 감사
sdd-parallel merge --wave 1        #    품질 게이트 및 main 3-way 병합
```

**실행 취소 및 검사:** `abort-wave --wave 1` · `rollback-wave --wave 1 --save-backup` (LIFO + 안전 브랜치) · `inspect --open` (`assets/inspector.html`).

- **Mode A — 대화형 지원:** `plan` → `inspect --open` → **CLI Action Bridge**로 `prepare` / `merge` 복사 후 `.worktrees/track-{a,b}` 감독.
- **Mode B — 오토파일럿:** `sdd-parallel autopilot --wave 1 --harness {antigravity,claude-code,codex} --execute [--policy {single-shot,cyclic-review}] [--max-iterations N] [--routing-file FILE]`.

👉 **[`docs/USER_GUIDE.md`](../../USER_GUIDE.md#3-interactive-wave-inspector--orchestration-modes-mode-a-vs-mode-b)** (Wave Inspector 및 모드) · **[Day-1 복구 런북](../../USER_GUIDE.md#4-day-1-troubleshooting--recovery-runbook)** 참조.

---

## 📂 실제 SDD 프로젝트 디렉토리 구조 (도입 전/후 비교)

<p align="center">
  <img src="../../assets/whats-inside-worktrees.png" width="100%" alt="sdd-parallel 저장소 구조: .parallel/ 상태 및 .worktrees/ 슬롯">
</p>

읽기 전용 **부패 방지 계층(Anti-Corruption Layer, ACL)** 어댑터가 원본 명세를 건드리지 않고 5개 SDD 포맷을 정규화합니다:

| SDD 프레임워크 | 읽기 전용 아티팩트 (잠금) | 작업 탐색 대상 | 상태 동기화 |
| :--- | :--- | :--- | :--- |
| **Spec Kit** (`.specify/`) | `constitution.md`, `feature.json`, `spec.md`, `plan.md` | `specs/*/tasks.md` (`T001 [P]`) | 3-way Markdown |
| **BMAD** (`v6.3+/v7`) | `epic-*-context.md` (Zero Cache Invalidation) | `sprint-status.yaml`, `epics.md`, `spec-*.md` | 3-way YAML |
| **GSD** (`.planning/`) | `PROJECT.md`, `REQUIREMENTS.md`, `ROADMAP.md`, `STATE.md` | `phases/*/NN-NN-PLAN.md` | 중앙 `STATE.md` |
| **OpenSpec** (`openspec/`) | `openspec/specs/**`, `project.md`, `config.yaml`, 형제 변경 | `openspec/changes/<slug>/tasks.md` | 3-way Markdown |
| **Beads** (`.beads/`) | `.beads/config.yaml` | `.beads/*.jsonl` (`bd-101` + `blocks`) | 라인 단위 3-way JSONL |

<details>
<summary><b>🌱 예시: GitHub Spec Kit (<code>.specify/</code> &amp; <code>specs/*/tasks.md</code>) — <code>plan</code> + <code>prepare --wave 1</code> 후</b></summary>

```text
my-project/
├── .parallel/{artifacts/wave-plan.json, history/, state.json}
├── .specify/…                         # 원본 유지
├── .worktrees/
│   ├── track-a/                       # Wave 1 → T002
│   │   ├── .specify/memory/constitution.md    # 🔒 읽기 전용
│   │   ├── specs/001-telemetry/{plan,spec}.md # 🔒 읽기 전용
│   │   ├── specs/001-telemetry/tasks.md       # ✍️ 쓰기 가능
│   │   ├── .tmp/track-context.md      # 👻 숨김 (info/exclude)
│   │   ├── .parallel-lock.json        # 👻 숨김 (info/exclude)
│   │   └── ACTIVE_TRACK.md            # 👻 → /speckit.implement T002
│   └── track-b/                       # Wave 1 → T003
└── specs/… & src/…                    # main 원본 유지
```

</details>

범례: 🔒 읽기 전용 (`chmod a-w` + `PreToolUse` 거부) · 👻 숨김 (`info/exclude`) · ✍️ 쓰기 스코프.  
👉 5개 전체 도입 전/후 트리(**Spec Kit, BMAD, GSD, OpenSpec, Beads & Custom SDD**): **[`docs/USER_GUIDE.md` 섹션 2](../../USER_GUIDE.md#2-sdd-project-layouts-before--after-all-5-frameworks)**.

---

## 🔌 기존 개발 스택에 즉시 통합 (종속성 없음)

`sdd-parallel run-guide --wave 1`이 슬롯별 네이티브 명령어를 출력합니다(`ACTIVE_TRACK.md`에도 기록):

| SDD 키트 | 트랙별 네이티브 명령어 |
| :--- | :--- |
| GitHub Spec Kit | `/speckit.implement T002` |
| BMAD Method | `/bmad-build 1-2` |
| GSD | `/gsd-execute-phase 01-02` |
| OpenSpec | `/openspec-apply normalize-telemetry` |
| Beads | `bd update bd-102 --status in-progress` |

> 📦 **Spec Kit 확장 (`extension.yml`):** `specify extension add --from https://github.com/stopActingSoSmall/sdd-parallel/archive/refs/tags/v0.2.5.zip` (또는 `specify extension add sdd-parallel`)로 `/specify plan-waves`, `/specify prepare-wave --wave 1`, `/specify merge-wave --wave 1`을 추가합니다.

| 하네스 | 검증 등급 | 연동 방식 |
| :--- | :---: | :--- |
| **Claude Code** (`claude`) | `CI-Certified (v2.1.81+)` | `.claude/settings.local.json` 자동 인식(`blockWritesOutsideWorkingDirectories` + `PreToolUse` + `chmod a-w`) 또는 `autopilot --wave 1 --harness claude-code --execute`. |
| **OpenAI Codex CLI** (`codex`) | `CI-Certified (v0.174.0+)` | `.codex/hooks.json` 자동 프로비저닝(`Bash`/`shell`/`exec_command`/`apply_patch`용 `PreToolUse`), `--json` `thread_id`, POSIX `workspace-write`(Windows `danger-full-access`) + `verify-wave`. |
| **Google Antigravity** (`agy`) | `Contract-Verified (v1.5.24)` | `prepare --wave 1 --antigravity-layout`으로 슬롯을 `~/.gemini/antigravity/worktrees/<Project>/track-a`에 배치; `install-plugin`이 경고 없는 `hooks.json` 생성(`agy plugin validate --strict`). |
| **Cursor, Windsurf, OpenCode, Aider, Cline, Trae** | `Zero-Config Worktree / MCP` | 무설정 `.worktrees/track-{a,b,c}`, `chmod a-w`, `ACTIVE_TRACK.md`, 외부 worktree용 `claim-track`, `verify-wave`, stdio MCP 지원. |

👉 상세 레시피(`local` `.worktrees/` vs `--antigravity-layout`, `claim-track`, MCP)는 **[`docs/USER_GUIDE.md` 섹션 1](../../USER_GUIDE.md#1-harness-connection-recipes-local-slots-vs-antigravity-layout)** 참조.

---

## 🔍 시스템 아키텍처, 수학적 모델 및 상세 분석 문서

- 📘 **[운영자 사용자 가이드 & Day-1 런북 (`docs/USER_GUIDE.md`)](../../USER_GUIDE.md)**: 하네스 설정, 5개 도입 전/후 트리, Wave Inspector, 복구 런북
- 📖 **[01 — 핵심 제품 브리프](../../dossier/01_CORE_PRODUCT_BRIEF.md)** · **[02 — 시스템 기능 백서](../../dossier/02_SYSTEM_CAPABILITIES_WHITE_PAPER.md)** · **[03 — 통합 명세서](../../dossier/03_INTEGRATION_AND_ECOSYSTEM_SPEC.md)**
- 📊 **[04 — 경쟁 분류 체계](../../dossier/04_COMPETITIVE_AND_BENCHMARK_TAXONOMY.md)** · **[07 — E2E 데모 가이드](../../dossier/07_STANDALONE_DEMO_AND_E2E_WALKTHROUGH.md)** · **[아키텍처 SSOT](../../../ARCHITECTURE.md)** · **[도시에 목차](../../dossier/README.md)** · **[RU 도시에](../ru/dossier/)**

<details>
<summary><b>❓ 핵심 엔지니어링 질문 및 정직한 적용 한계 (FAQ)</b></summary>

1. **코드를 작성하기도 전에 플래너가 어떻게 `write_files`를 알 수 있나요?**
   3단계 보호 계층으로 동작합니다: **(a)** 명세에 선언된 명시적 경로(`Code Map`, `Files:`, GSD XML `<files>`, 백틱 경로) → **(b)** 언급된 함수/클래스 이름을 $O(1)$에 파일로 해석하는 Pre-Wave AST 심볼 링커 → **(c)** 동적 스코프 에스컬레이션(`.tmp/scope-escalation.json`): `PreToolUse`가 거부된 범위 밖 편집을 기록하고, `verify-wave`가 해당 작업을 Wave $K+1$로 이월하며(비워진 슬롯을 초기화하고 `.parallel/wave-plan.json`을 저장), `merge`가 갱신된 계획에 따라 병합을 실행합니다.
2. **TypeScript, Go, Rust 또는 비-Python 저장소는 어떻게 처리하나요?**
   정직한 한계: 내장된 무의존성 AST 스캐너(`ast_scanner.py`)와 3-way 레지스트리 병합기(`registry_merger.py`)는 Python을 네이티브로 파싱합니다. 다중 언어 저장소(TS/JS, Go, Rust, Java)의 경우 `sdd-parallel`은 명세의 명시적 파일 목록, 선택적 Tree-sitter 사이드카 **`code-review-graph`**(`CRGSidecarAdapter`), `contract_globs`, `DEPENDENCY_DRIFT` 락파일 검사, 그리고 충돌 트랙을 안전하게 격리하는 **`Partial Barrier Merge`**(`merge` 기본값)에 의존합니다.
3. **에이전트가 셸(`sed -i`, `python -c`, `cp`)로 `PreToolUse` 훅을 우회할 수 있지 않나요?**
   통제는 단일 훅에 의존하지 않는 **3계층 심층 방어(3-Tier Defense-in-Depth)**로 작동합니다: **Tier 1**(`PreToolUse` + `Bash`/`run_command`/`powershell` 리다이렉션 및 인라인 쓰기를 검사하는 터미널 가드) → **Tier 2**(Spine 및 형제 트랙 소유 파일에 대한 OS 수준 `chmod a-w` 잠금) → **Tier 3**(실제 `git diff merge-base...HEAD`를 감사하고 위반 시 병합을 차단하는 `verify-wave`).
4. **AST는 계층 간 계약(Pydantic JSON → TS 프론트엔드, SQL FK, OpenAPI)을 볼 수 없지 않나요!**
   맞습니다 — 정적 임포트 그래프는 구문 경계에서 멈춥니다. `sdd-parallel`은 **`DEFAULT_CONTRACT_GLOBS`**(`**/schemas/**`, `**/migrations/**`, `openapi.*`, `*.proto`, `*.graphql`)와 `.parallel-config.json`의 프로젝트별 `file_roles`를 통해 이 간극을 선언적으로 메우며, 계층 간 계약을 엄격한 `SPINE` 직렬화로 강제합니다.

</details>

<details>
<summary><b>🏛️ 엔진 내부 아키텍처 및 9대 핵심 불변성 원칙</b></summary>

```mermaid
flowchart TD
    Inputs["1. SDD 어댑터\n(BMAD, Spec Kit, GSD, OpenSpec, Beads)"] --> Engine["2. AST + CRG + BSPWaveScheduler\n(SPINE / ADDITIVE_REGISTRY / Kahn DAG)"]
    Engine --> Actuation["3. 고정 슬롯 (track-a/b/c)\n(3계층 Scope Guard + verify-wave)"]
    Actuation --> Barrier["4. merge-wave\n(3-Way 상태 병합기)"]
    Barrier -. 오류 / 취소 .-> Rollback["LIFO 롤백\n(abort-wave / rollback-wave)"]
```

1. **워크트리 오염 제로:** 경계 파일을 `info/exclude`로 숨겨 `git status --porcelain`을 비워 둡니다.
2. **캐시 무효화 제로:** 사전 컴파일된 컨텍스트는 읽기 전용으로 유지하고 상태는 `.parallel/`에 저장합니다.
3. **100% 커버리지 및 비순환성:** Kahn 검증으로 작업 누락과 순환 의존성 0건을 보장합니다.
4. **영향 반경 격리:** 배타적 쓰기($W_A \cap W_B = \emptyset$) 및 시맨틱 영향($W_A \cap I_B = \emptyset$).
5. **범용 과적합 방지:** `SPINE`, `ADDITIVE_REGISTRY`, `STANDARD`를 AST와 중심성만으로 도출합니다.
6. **고정 슬롯:** `track-a/b/c`를 제자리 재설정(`git checkout -B` + `git clean -fd`)으로 재사용합니다.
7. **3계층 가드:** `PreToolUse` + 터미널 가드(`Bash`, `run_command`) + OS `chmod a-w`.
8. **단조 상태 반격자:** $\texttt{backlog}(0) < \dots < \texttt{done}(4)$ 규칙으로 마커 없이 병합합니다.
9. **LIFO 롤백:** 역순 되돌리기 및 `backup/wave-<K>-before-rollback-*` 안전 브랜치 생성.

</details>

---

## 🛠️ 전체 CLI 명령어 레퍼런스

<details>
<summary><b>클릭하여 펼치기: 16개 서브커맨드 및 플래그 전체 목록</b></summary>

공통 플래그: `--repo REPO`, `--max-tracks N`, `--kit KIT`, `--routing-file FILE`, `--dry-run`, `--dynamic-worktrees`.

| 명령어 | 주요 플래그 및 역할 |
| :--- | :--- |
| `sdd-parallel demo` | `[--kit {...,all}] [--keep-temp] [--scaffold-only] [--output-dir DIR]` — 오프라인 데모 / 샌드박스. |
| `sdd-parallel plan` | `[--include-done] [--plan-source {auto,plan,specs}] [--output-dir DIR]` — `wave-plan.json` 생성. |
| `sdd-parallel prepare --wave K` | `[--headless] [--antigravity-layout]` — 슬롯 프로비저닝, OS 잠금, 경계 주입. |
| `sdd-parallel claim-track --wave K` | `--track <id> --worktree <path> [--headless]` — 기존 worktree에 잠금 연결. |
| `sdd-parallel run-guide --wave K` | `[--antigravity-layout]` — 슬롯별 네이티브 실행 명령어 출력. |
| `sdd-parallel verify-wave --wave K` | `[--defer-ast-violations]` — `.parallel-lock.json`, `merge-base` diff, 병합 전 `ast_diff_gate` 및 스코프 에스컬레이션 기준으로 슬롯 감사. |
| `sdd-parallel merge --wave K` | `[--skip-gates] [--strict-gates] [--partial-merge\|--no-partial-merge] [--cleanup]` — 게이트 검증, AST/상태 3-way 병합, `Culprit Isolation`을 동반한 기본 부분 커밋(또는 `--no-partial-merge` 시 원자적 롤백). |
| `sdd-parallel abort-wave --wave K` | 고정 슬롯을 제자리에서 `HEAD`로 리셋(또는 `--dynamic-worktrees`에서 브랜치 삭제). |
| `sdd-parallel rollback-wave --wave K` | `[--to-commit COMMIT] [--save-backup\|--no-backup]` — LIFO 되돌리기 + 안전 브랜치 + 상태 복원. |
| `sdd-parallel merge-status` | `--base B --ours O --theirs T --out OUT` — `sprint-status.yaml` 3-way 병합. |
| `sdd-parallel check-lock` | `--file PATH [--tool TOOL]` — 활성 잠금 매니페스트 대비 쓰기 검증. |
| `sdd-parallel install-plugin` | `[--target-dir DIR]` — 이식형 Antigravity 플러그인 설치. |
| `sdd-parallel init-custom` | `[--specs-dir DIR] [--format {markdown,yaml}] [--test-cmd CMD] [--non-interactive]` — `.parallel/custom-kit.yaml` 초기화. |
| `sdd-parallel autopilot --wave K` | `[--harness {antigravity,claude-code,codex}] [--antigravity-layout] [--execute] [--policy {single-shot,cyclic-review}] [--max-iterations N]` — 트랙 자동 실행. |
| `sdd-parallel bench` | `[--since REV] [--until REV] [--demo] [--format {text,json}] [--output-file FILE]` — 정적 모델 대비 머지 폭탄 백테스트. |
| `sdd-parallel inspect` | `[--plan PATH] [--output PATH] [--open]` — HTML Wave Inspector 열기. |

</details>

---

## 🚢 릴리스 매트릭스: 완료 항목 (v0.2.5) vs 로드맵

### ✅ `v0.1.0 – v0.2.5` 구현 완료 항목
- [x] BSP 웨이브 스케줄러(Kahn 비순환성) + AST 핫스팟 스캐너 + `code-review-graph v2.3.9` 사이드카 + Spine 버킷 락(클래스 C) 및 `NAMESPACE_COLLISION`(클래스 D).
- [x] 병합 전 `ast_diff_gate.py`: 가상 Tarjan 임포트 순환(클래스 G), 시그니처/기본값 드리프트(클래스 A/B), AST 슁글 중복 헬퍼(클래스 F), 락파일 충돌(클래스 H).
- [x] Partial Barrier Merge(CLI `merge` 기본값, 원자적 롤백을 위한 `--no-partial-merge`), OCC 중심성 순서 지정, 결정론적 `Culprit Isolation`, `.parallel/barrier-feedback-<story_id>.json` NACK 주입 및 DAG 테일 재스케줄링(`reschedule_remaining_waves`).
- [x] Python AST 기반 3-way `ADDITIVE_REGISTRY` 병합기(`registry_merger.py`, fail-closed 폴백) + fail-closed 파일 내 AST 함수 격리 검사(`are_functions_isolated`) 및 수신자 힌트 기반 라우터 데코레이터.
- [x] 제자리 재설정, `info/exclude` 마스킹, `.venv`/`node_modules` NTFS Junctions (Windows, no admin) / POSIX symlinks를 지원하는 고정 슬롯(`track-a/b/c`).
- [x] 3계층 스코프 가드(`PreToolUse` + `Bash`/`shell`/`exec_command`/`apply_patch`/`notebook_edit` 터미널 가드 + `chmod a-w`), 심볼 링커, `.tmp/scope-escalation.json`.
- [x] 단조 3-way 상태 병합기(YAML, Markdown, `STATE.md`, JSONL) + LIFO 트랜잭션 롤백.
- [x] 6개 SDD 어댑터(Spec Kit + `extension.yml`, BMAD v7/`stories.yaml`/`bmad-loop`, GSD, OpenSpec, Beads, Custom `init-custom`) 및 엄격한 `AmbiguousMultiKitError` 멀티 키트 가드.
- [x] 오프라인 `demo --kit all`, `bench` 8-클래스 백테스트, HTML Wave Inspector(`inspect --open`), `--scaffold-only`, 영/러 `docs/DESIGN_QA.md`.
- [x] 선언형 `HARNESS_REGISTRY`(`harnesses.py`) + 3계층 하네스 검증 피라미드(mock API 대상 `CI-Certified` Claude Code 및 Codex E2E + `Contract-Verified` Antigravity 엄격 플러그인), `--routing-file`, `TaskStructuralSignals`, `stdin=DEVNULL`.
- [x] 클린 클론 CI(Ubuntu/macOS/Windows, Python 3.11–3.13), `harness-integration.yml` E2E 게이트 및 PyPI Trusted Publishing.

### 🚧 `v0.2.6` 및 `v0.3+` 로드맵 예정 항목
- [ ] **`v0.2.6` (오픈소스 하네스 확장):** **OpenCode**(`anomalyco/opencode` / `@opencode/cli`) 네이티브 드라이버 및 E2E 인증, **DeepSeek Harness**(`deepseek-ai/deepseek-harness`) 및 **Gemini CLI**(`google-gemini/gemini-cli`) Discovery Spike 및 통합.
- [ ] **`v0.3.0`:** System-1 의도 추출기(`TaskIntentVector`) 및 Decision-1 쌍별 충돌 분류기(`INTENT_COLLISION`).
- [ ] **`v0.3.1+`:** `BoundedCyclicReviewPolicy` 네이티브 CLI 리뷰어 연결, Antigravity `/swarm` 브리프 익스포터(`--format swarm-brief`), 다중 언어 Tree-sitter AST.

---

## 🤝 문의 및 협업

- **연구, 지원금 및 비공개 문의:** [sdd-parallel@metrichub.dev](mailto:sdd-parallel@metrichub.dev)
- **아키텍처 Q&A 및 커뮤니티:** [GitHub Discussions](https://github.com/stopActingSoSmall/sdd-parallel/discussions)
- **보안 취약점 제보:** [SECURITY.md](../../../SECURITY.md) 참조

---

## 🛠️ 기여 안내, 로컬 개발 및 보안 정책

```bash
git clone https://github.com/stopActingSoSmall/sdd-parallel.git && cd sdd-parallel && uv sync
uv run pytest && uv run mypy --strict src/sdd_parallel && uv run ruff check src/ tests/ scripts/
uv run sdd-parallel demo --kit all
```

- **기여:** [Contributing Guide](../../../CONTRIBUTING.md) · **보안:** [Security Policy](../../../SECURITY.md) · **라이선스:** [MIT](../../../LICENSE) (음성 내레이션: [ElevenLabs](https://elevenlabs.io) 및 [Google Gemini](https://ai.google.dev/)).

### 💼 상용 감사 및 엔터프라이즈 모노레포 지원

고정 범위 B2B 감사(**Parallel SDD Readiness & Blast-Radius Audit**, \$500–\$2,500): `sdd-parallel bench` 회고 분석, 맞춤형 `.parallel-config.json`(`contract_globs`, spine 직렬화, 품질 게이트) 및 HTML Wave Inspector 리포트를 **[GitHub Discussions](https://github.com/stopActingSoSmall/sdd-parallel/discussions)**를 통해 제공합니다.
