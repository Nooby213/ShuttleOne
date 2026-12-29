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
| 005 | Superseded by 014 | External sources disabled pending approval, synthetic fixtures | No assumed permissions or live capabilities |
| 006 | Proposed | User account/alerts after core information | Faster meaningful early demo |
| 007 | Proposed | Separate model/variant/offer/history | Accurate product matches and comparisons |
| 008 | Proposed | Aggregate athlete statistics by default | Minimize personal-data exposure |
| 009 | Proposed | AI read-only structured tools + approved document RAG | Accuracy, clear authority and manageable risk |
| 010 | Chosen name | ShuttleOne / 셔틀원 | User selected service name; trademark/domain availability unverified |
| 011 | Proposed | Own club sessions & scores separate from imported tournaments, share pure scoring rules and event infrastructure | First-party private data and authority separate from public sources |
| 012 | Proposed | Seeded constrained draw + preview/versioned publish | Reproducible fair pairing; future-only replan; avoid silent constraints relaxation |
| 013 | Accepted for M0 | Python 3.13 + uv, Node 24 LTS + pnpm, PostgreSQL 18 | [adr/013-toolchain.md](adr/013-toolchain.md) |
| 014 | Accepted 2026-12-27 | Collect real data continuously; official APIs are preferred, not required. Open licences are approved in a reviewed seed list, other providers after their consent | Real service instead of a mock portfolio; still no bypassing and no unverified source enabled. [DATA_COLLECTION_STRATEGY.md](DATA_COLLECTION_STRATEGY.md) |
| 015 | Accepted 2026-12-28 | Imported draws are snapshots of the source, clubs only | [adr/015-draw-snapshots.md](adr/015-draw-snapshots.md) |
| 016 | Proposed 2026-12-28 | Club play for one operator without a login, local only | [adr/016-single-operator-clubs.md](adr/016-single-operator-clubs.md) |
| 017 | Proposed 2026-12-29 | Private site with real data behind the owner's login, on Render and Neon free | [adr/017-private-hosting.md](adr/017-private-hosting.md) |

## Open decisions / blockers
- [x] Service name: ShuttleOne(셔틀원).
- [ ] Hosting of a public site (the private one is ADR 017), domain/trademark check, first target users.
- [ ] Actual source provider APIs/feeds/terms, bracket and score granularity, redisplay and retention permissions, contact person.
- [x] Version selection and package managers: ADR 013. Run commands: README.md (checked on Linux, not yet on Windows).
- [ ] Ruleset mapping, authoritative conflict/correction precedence for licensed data.
- [ ] Official registration dataset definitions, missing demographics, cadence.
- [ ] Geography provider/licensing, authentication/notification provider.
- [x] Repository: https://github.com/Nooby213/ShuttleOne (public, default branch master).
- [ ] Whether real-time score is P0 release blocker or result-only acceptable until permission.
- [ ] Club preferred formats, tie-break settings, private/public access, skill rating semantics, guest confirmation and data retention. Default design is private club and own match authorization.

## Current progress (update after each milestone)
- Date: 2026-12-28 KST
- Milestone: M0 done except provider permissions (M0-05). M1 done with synthetic sources. D1 (real data) started: the registration file, BKPLAY, badmintongame and two shops are collected. M2: draws and results of the two tournament sites, without live scores. M3-A: club meetings for one operator
- Implemented: API foundation (config, JSON logs, request ID, error envelope, health), regions and sources tables with seeds, synthetic tournament generator, home page, CI workflow; tournament list, calendar, filters and detail (API and web), demo loader (`python -m app.demo.load`), Playwright E2E; collector pipeline with two synthetic sources, duplicate review with undo, local-only /admin; registration statistics page (/players/statistics) and scheduled collection (`--watch`, `--due`); draws, results and club matches (/draws/{id}, /tournaments/{id}/club); price comparison of rackets, strings and shuttlecocks from two shops with price history (/products); target price per variant with notifications on the site (/products/alerts, local only); club members, attendance, doubles rotation, scores and standings (/clubs, local only)
- Endpoints: GET /api/v1/health, /health/ready, /meta, /regions, /tournaments, /tournaments/{id}, /tournaments/{id}/draws, /tournaments/{id}/club-matches, /draws/{id}, /players/statistics, /players/statistics/districts, /products, /products/{id}, /products/{id}/prices, /price-alerts (local only), /clubs/* (local only), /admin/* (local only)
- Migrations: 0001 (regions, sources), 0002 (tournaments, divisions, source_records, tournament_sources), 0003 (collection_runs, merge_candidates, audit_logs, merges), 0004 (dataset_releases, athlete_statistics, source policy evidence), 0005 (sources.usage_scope, district_statistics), 0006 (products, listings, offers, price_history), 0007 (price_alerts, price_alert_hits), 0008 (draws, draw_entries, draw_standings, draw_matches), 0009 (clubs and seven club_* tables)
- Source approvals: ksoc-registrations (open licence); bkplay, bkplay-statistics, badmintongame and their draws, badmintonmarket and badmintonmania for the owner's personal local use only. The other candidate sources are disabled, and a database constraint refuses to enable an unapproved one
- Next task: D1-03 and D1-05 (need a data.go.kr service key), D1-06; M3-B. Check matches in progress on a real tournament day
- Known limitations: club pages open only for the owner, so members read the draw as copied text; the fairness of a rotation is counted by rounds, not minutes; a meeting's date, place and score rule cannot be edited after it is made; personal sources need the operators' consent before the site is shown to anyone else; offers match only when their names say the same model, so unknown wording leaves one product as two and there is no screen to join them yet; a shop that does not state weight or shipping is shown but not ranked against one that does; shoes are not collected; a target price is reported only on the site, because no delivery channel is chosen, and it stops matching when the shops' option names change its variant (the alert page then says that nobody sells it); provider grades outside S/A-D/초심 are kept as text and not filterable; scheduled collection needs its process, a cron entry or the Collect workflow with its secret; the change over time for districts starts with the first snapshot of 2026-12-27; the file's scope changed around 2023 without explanation; the download follows the portal page's button, which is not a documented API; official province codes are empty until checked against the government code file; grade codes (S/A/B/C/D/초심) are a proposed normalization, not checked against a provider; a merge shows one source's values and does not fill its gaps from the other; the markup of scheduled and running matches was never seen, so its parsing is unverified; a run over many draws is one transaction, so a crash loses up to 120 draws of work; ESLint 9 is past end of life but eslint-config-next needs a plugin that does not support ESLint 10
- Important risks: source access, data accuracy, stale score, club privacy and concurrency, scheduling fairness, personal-data display, solo development scope
- Manual entry (D1-06, done): tournaments entered by hand or by file at /admin/tournaments, stored under the source `manual`. Only these can be edited; a collected tournament is corrected by entering it and merging the two. An uploaded row is recognized by title and start date, so a changed start date makes a new entry. Entries exist only in the database of the site they were entered on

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
