# 08. Working context / Decisions / Handoff

## Product owner context
Building an original Korean badminton platform. Prioritize real usefulness, maintainability, code quality, learning and practical deployment. Explain new design decisions in Korean, with concrete alternatives and test evidence. No personal employer/customer details necessary in repository.

## Persistent context strategy
CLAUDE.md contains concise stable rules and a document map, not large raw data. Detailed contracts live in docs/. At start of each task read the relevant docs and current repository state rather than loading all large files into every conversation. Use ADR for durable decisions, status for transient facts. Claude Code root CLAUDE.md is project-level context; consult official help linked in sources. AGENTS.md points agents to common rules. Do not store private data, API keys, session tokens, unrelated discussions, full generated logs or unreviewed copied source data in context.

## Current decisions (proposed, verify during M0)
| ADR | Status | Decision | Reason / tradeoff |
|---|---|---|---|
| 001 | Proposed | Next.js + FastAPI + PostgreSQL modular monolith | Single developer, data/AI integration; fewer moving parts |
| 002 | Proposed | Separate scheduled worker + source adapters | Failure isolation and repeatable normalized data |
| 003 | Proposed | SQL first, Redis/search engine on need | Minimize complexity; later scale if measured |
| 004 | Proposed | SSE + transactional outbox/replay | One-way score feeds; consistency and recovery |
| 005 | Proposed | External sources disabled pending approval, synthetic fixtures | No assumed permissions or live capabilities |
| 006 | Proposed | User account/alerts after core information | Faster meaningful early demo |
| 007 | Proposed | Separate model/variant/offer/history | Accurate product matches and comparisons |
| 008 | Proposed | Aggregate athlete statistics by default | Minimize personal-data exposure |
| 009 | Proposed | AI read-only structured tools + approved document RAG | Accuracy, clear authority and manageable risk |
| 010 | Chosen name | ShuttleOne / 셔틀원 | User selected service name; trademark/domain availability unverified |
| 011 | Proposed | Own club sessions & scores separate from imported tournaments, share pure scoring rules and event infrastructure | First-party private data and authority separate from public sources |
| 012 | Proposed | Seeded constrained draw + preview/versioned publish | Reproducible fair pairing; future-only replan; avoid silent constraints relaxation |
| 013 | Accepted for M0 | Python 3.13 + uv, Node 24 LTS + pnpm, PostgreSQL 18 | [adr/013-toolchain.md](adr/013-toolchain.md) |

## Open decisions / blockers
- [x] Service name: ShuttleOne(셔틀원).
- [ ] Hosting budget, domain/trademark check, first target users.
- [ ] Actual source provider APIs/feeds/terms, bracket and score granularity, redisplay and retention permissions, contact person.
- [x] Version selection and package managers: ADR 013. Run commands: README.md (checked on Linux, not yet on Windows).
- [ ] Ruleset mapping, authoritative conflict/correction precedence for licensed data.
- [ ] Official registration dataset definitions, missing demographics, cadence.
- [ ] Geography provider/licensing, authentication/notification provider.
- [x] Repository: https://github.com/Nooby213/ShuttleOne (public, default branch master).
- [ ] Whether real-time score is P0 release blocker or result-only acceptable until permission.
- [ ] Club preferred formats, tie-break settings, private/public access, skill rating semantics, guest confirmation and data retention. Default design is private club and own match authorization.

## Current progress (update after each milestone)
- Date: 2026-12-27 KST
- Milestone: M0 done except source permission (M0-05). M1 done with synthetic sources; a real source waits for permission
- Implemented: API foundation (config, JSON logs, request ID, error envelope, health), regions and sources tables with seeds, synthetic tournament generator, home page, CI workflow; tournament list, calendar, filters and detail (API and web), demo loader (`python -m app.demo.load`), Playwright E2E; collector pipeline with two synthetic sources, duplicate review with undo, local-only /admin
- Endpoints: GET /api/v1/health, /health/ready, /meta, /regions, /tournaments, /tournaments/{id}, /admin/* (local only)
- Migrations: 0001 (regions, sources), 0002 (tournaments, divisions, source_records, tournament_sources), 0003 (collection_runs, merge_candidates, audit_logs, merges)
- Source approvals: none. All 9 seeded sources are disabled, and a database constraint refuses to enable an unapproved one
- Next task: M2 T04 schema and synthetic fixtures for stages, entries, matches and slots
- Known limitations: official province codes are empty until checked against the government code file; grade codes (S/A/B/C/D/초심) are a proposed normalization, not checked against a provider; a merge shows one source's values and does not fill its gaps from the other; replacing divisions on import must be revisited when matches refer to them (M2); ESLint 9 is past end of life but eslint-config-next needs a plugin that does not support ESLint 10
- Important risks: source access, data accuracy, stale score, club privacy and concurrency, scheduling fairness, personal-data display, solo development scope

## Task prompt template
```text
작업 ID: T04
목표: 조별 리그와 본선 대진표에 필요한 데이터 모델 및 조회 API를 구현.
CLAUDE.md, 03-DATA-API.md, 04-LIVE-SCORE.md, 관련 기존 코드를 읽어.
범위: division/stage/entry/match/slot 및 synthetic fixtures. 아직 외부 수집, AI, 결제, 실시간 연결은 하지 마.
선행 조건을 확인한 뒤 구현 계획과 변경 파일, 테스트 계획 제시.
승인된 범위 구현 후 테스트 실행. 실제 결과, 남은 문제, 커밋 메시지 제안과 컨텍스트 변경 내용을 보고.
```

## New session prompt
```text
CLAUDE.md, docs/08-CONTEXT.md, docs/07-ROADMAP.md를 읽고 git status 및 최근 커밋/테스트 상태를 확인해줘.
현재 완료한 기능과 다음 작업을 근거와 함께 정리해줘. 모르는 부분을 구현 완료로 추정하지 마.
이번 작업에 필요한 설계 문서만 추가로 읽고, 기존 변경은 보존해줘.
```

## ADR template
- ADR ID / title / status / date:
- Context & problem:
- Considered options:
- Decision & why:
- Consequences and risks:
- Test/migration/rollback:
- Revisit condition:
- Related PR/commit:

## Handoff template
- Task ID, branch, commit SHA (if exists), actual modified files:
- What changed / data model/API changes:
- Test commands + actual results / skipped tests with reason:
- Open issues and source approval state:
- Next smallest task:
- Proposed commit message:
