# 06. Git Convention & Engineering Quality

## Branch
- main: 배포 가능한 상태, 보호(필요 시 PR/CIs 필수). 초기 1인 개발은 짧은 feature branch + PR 위주; develop은 도입 이유가 생길 때만.
- feat/T01-tournament-list, fix/T06-score-reconnect, refactor/source-adapter, docs/architecture, chore/bootstrap
- 분기 전에 git status / diff / log 확인, 사용자 변경 보존. 목적 단위로 쪼개고 PR은 작게 유지한다. merge/rebase 방식은 사용자 정책 준수. 이미 공유된 브랜치는 승인 없이 history rewrite 금지.

## Conventional Commits
형식: type(scope): imperative description
- type: feat, fix, docs, style, refactor, perf, test, build, ci, chore, revert.
- scope: frontend, api, db, tournament, score, bracket, collector, player, product, club, draw, match, auth, alert, admin, infra, ci, ai, docs, deps 중 합리적인 범위.
- 영어 명령형, 소문자로 시작, 마침표 없음, 제목 가급적 72자 이내(프로젝트 규칙). 왜/무엇/위험은 body에. ticket ID는 footer Refs: T04 등.
- breaking change는 feat(api)!: ... 및 BREAKING CHANGE: 설명. 기존 API 소비자/DB rollback 검토.
- 유형별 예시:
```text
feat(tournament): add regional tournament filtering
feat(bracket): support group stage and knockout fixtures
feat(club): add session check-in and member roles
feat(draw): generate fair seeded doubles rotations
fix(match): prevent overlapping court and participant assignments
fix(score): reject stale club score revisions
test(club): prevent cross-club access
feat(score): stream match revisions via sse
fix(score): ignore duplicate source events
fix(product): exclude incompatible racket variants from price comparison
refactor(collector): extract source adapter interface
perf(api): index tournament status and start date
test(score): cover replay after reconnect
docs(architecture): document source approval policy
build(deps): pin backend dependencies
ci: run backend and frontend checks
chore(infra): configure local docker compose
revert: revert score fanout change
```
- Conventional Commits 원문: https://www.conventionalcommits.org/en/v1.0.0/
- Commit 하나는 하나의 목적. 테스트/마이그레이션은 해당 기능과 같이 검증 가능한 한 변경에 포함; 무관한 포맷팅/리팩터링 분리.
- 커밋 전에 diff 확인, secret scan, 실제 실행 검사 확인. Claude는 사용자가 요청할 때만 실제 커밋/푸시 수행. force push, reset --hard, 실 DB 삭제/마이그레이션, 자동 배포는 별도 확인 없이 금지.

## PR template
```markdown
## 목적 / 관련 태스크
- Txx:
## 변경 사항
- 
## 검증 결과
- [ ] 단위 테스트
- [ ] 통합 테스트
- [ ] E2E / UI 확인 (해당 시)
- [ ] lint/typecheck/build
- 미실행 검사 및 사유:
## 데이터 계약 / 마이그레이션 / 호환성
- 
## 보안 / 개인정보 / 외부 데이터 허용 여부
- 
## 스크린샷/API 예시 (해당 시)
- 
## 운영 영향 / 롤백 / 알려진 문제
- 
```

## Code quality
- Python: ruff, pytest, mypy 또는 pyright 프로젝트 설정. 명확한 Pydantic validation, async I/O correctly awaited, no blocking calls on event loop.
- TS: strict, eslint, prettier (repo config), Vitest; avoid any except deliberate boundary. UI semantic/a11y and responsive.
- SQL: migrations via Alembic, no schema changes on startup implicit production DB; transactions for state changes; parameterized SQL.
- CI: reproducible locked dependency install, backend lint/type/test, frontend lint/type/test/build, migration test against disposable PostgreSQL, integration fixtures, secret scan. Actual commands are decided in bootstrap and documented; no invented test pass.
- Integration tests: authorized source adapter mocked network or synthetic fixtures; external real websites are not called in CI by default.
- E2E: search/filter, tournament detail, bracket layout, score stream reconnection, price search & compare, auth/admin permissions, club join/invite/roster/draw/score/confirm/standings, cross-club security.
- Performance baseline: seeded test data and realistic concurrency; record sample size, p95, resource profile, commit SHA. Compare before/after. Do not invent benchmarks.
- Security: least privilege, dependency scans, secrets in env, .gitignore includes .env*, exceptions .env.example; node_modules, build outputs, venv, DB dumps, real payloads, logs, private local agent settings. Avoid committing sensitive context. No real personal data in fixture.
- Changelog & semantic versioning after release. Deploy only after CI and explicit approval, staging verification, DB backup, migration/rollback plan. Document environment variables with names/defaults only.

## Definition of Done
1. 요구사항 ID 및 인수 기준 충족. UX 빈/로딩/오류/지연 상태.
2. 관련 unit/integration/e2e tests and actual results.
3. API/schema migration, backward-compatibility and doc changes.
4. No duplicate events/rows on retry, no private data exposure, source policy compliance.
5. Review diff, performance risk, log/metric, known limitations.
6. Update docs/08-CONTEXT.md progress or split ongoing state in docs/STATUS.md later; summarize remaining work and proposed commit.
