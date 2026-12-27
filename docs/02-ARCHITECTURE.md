# 02. System Architecture

## 결정
초기 인원 1명, 운영비/개발 복잡도 최소화, 서비스 확장 목표. 모듈러 모놀리스 + 별도 수집 Worker. 독립적으로 실패할 수 있는 수집 작업을 사용자 요청 처리와 분리. 초기 서버는 Docker Compose 기반 단일 노드 배포를 가정하며 실제 예산과 트래픽에 맞춰 조정.

```mermaid
flowchart TB
 U[PC / 모바일] --> N[Reverse proxy / TLS]
 N --> W[Next.js SSR / PWA]
 N --> A[FastAPI /api/v1]
 W --> A
 A --> D[(PostgreSQL)]
 J[Scheduler] --> C[Worker / Source adapters]
 X[이용 조건을 확인한 API / 피드 / 파일 / HTML] --> C
 M[관리자 등록 / 파일 업로드] --> C
 C --> D
 C --> O[수집 상태 / 알림 / Outbox]
 O --> D
 A --> S[SSE 라이브 스트림]
 S --> U
 D --> R[Redis pub/sub 및 cache: 필요 시]
 R --> A
```

## 스택
| 영역 | 초기 | 필요 시 확장 |
|---|---|---|
| 웹 | Next.js App Router, TS, Tailwind CSS | PWA, CDN |
| 서버 | FastAPI, Pydantic, SQLAlchemy, Alembic | API 수평 확장 |
| DB | PostgreSQL, pg_trgm(한국어 초성/형태소는 별도 검토), FTS | PostGIS, OpenSearch/Elasticsearch |
| 수집 | HTTPX, BeautifulSoup, 공식 파일 parser, 승인된 경우 Playwright | queue/worker 수평 확장 |
| 스케줄러 | cron 또는 단일 스케줄러, Postgres lock | Celery Beat + Redis |
| 실시간 | SSE + DB replay/event outbox, polling fallback | Redis pub/sub fanout, 작업 큐 |
| 테스트 | pytest, Vitest, Playwright E2E | 부하 테스트 |
| CI | GitHub Actions | staging 승인 기반 배포 |
| 운영 | Docker Compose, reverse proxy, TLS, 구조화 로그, healthchecks | Sentry, Prometheus/Grafana, 관리형 DB |
| AI | P2 이전 제외 | LangGraph + Qdrant/pgvector, BM25, reranker |

## 구조
```
frontend/             # app routes, feature modules, shared components, API client
backend/
  app/core/           # config, logging, authentication, errors, dependency injection
  app/modules/
    tournaments/      # routes, schemas, services, repositories, models
    matches/          # imported match live scoring, brackets, results
    clubs/            # club membership/invite, session/attendance, draw/rotation
    club_matches/     # own match operation, score confirmation and standings
    players/
    products/
    users/
    notifications/
    admin/
  migrations/
  tests/
worker/
  collectors/         # source-specific adapters
  normalizers/
  validators/
  pipelines/
  scheduler/
  tests/fixtures/     # synthetic fixtures only by default
ai/                   # optional, add in P2
infra/
docs/
.github/workflows/
docker-compose.yml
.env.example
```

Domain rules in service layer, no UI parsing rules embedded in backend API. Worker shares domain schema / supported application write interface, not HTTP scraping from frontend. Keep migrations under backend. Do not introduce a package until needed; define shared contracts, not circular imports. Frontend API type generation from OpenAPI when stable.

## 수집 파이프라인
구현(M1): 별도 패키지 대신 `backend/app/collectors/`에 두고 `python -m app.collectors`라는 독립 프로세스로 실행한다. 모델과 검증을 API와 공유하려면 같은 패키지가 단순하고, 프로세스가 달라 장애는 격리된다.

구현(공공데이터 POC): 실행 기록과 잠금은 `pipeline.run_logged`, HTTP는 `http.SourceClient`(허용 호스트, HTTPS, 간격, 시간·크기 제한, 재시도)가 공통으로 맡고, 데이터 종류마다 fetch → parse → normalize → validate → upsert를 따로 구현한다. 파일은 수정일과 SHA-256으로 변경을 감지한다. 스케줄러(Cron)와 outbox는 아직 없다. 원칙은 [DATA_COLLECTION_STRATEGY.md](DATA_COLLECTION_STRATEGY.md)를 따른다.

1. Source adapter supports fetch(cursor/window), normalize(raw), validate(model), identity and capability tags. External schemas are UNKNOWN until approved & documented.
2. Extract → normalize → validate → idempotent upsert → resolve cross-source match → transactional outbox → notifications / cache invalidation.
3. Keys: source_id + entity_type + external_id; for sources lacking stable IDs use reviewed deterministic key and record collision observability; never merge purely by name. Compute content hash and changes.
4. Preserve origin/provenance: source URL, external key, observed_at (UTC), source_updated_at if available, last success, approved capabilities, confidence. Raw data retention only as permitted, redact personal info; fixture default synthetic.
5. Error handling: bounded timeout, exponential backoff+jitter, Retry-After, per-source concurrency/rate limits, circuit breaker/disable flag, failed job log + manual retry. Avoid retrying permanent 4xx except suitable 429 handling. Never evade site restrictions.
6. Scheduler polling examples: tournament dates 3–6h, registration 1–3h, products 6–12h, active scores only with approved feed frequency (e.g. 15–60s if explicitly permitted), registered player aggregate on source release, facilities weekly. Actual rate is contractual. No per-user external requests. Stop live polling after terminal state and run authorized reconciliation.
7. Dedup candidate: tournament normalized title + date + location + organizer; normalize spacing, region, years but not misleading variants. Human review uncertain duplicates, separate source records, reversible merge. Products use brand+model code+generation+variant, manual review if ambiguity.
8. Partial success and stale data: persist last good state, report failure timestamp and source status; never replace valid fields with missing values solely due to parsing issue.

## 검색 설계
SQL normalized filters for schedules, prices, regions, grade, sport category, date. pg_trgm + alias table for product names, model codes; index appropriate columns, evaluate explain plan. Pagination cursor or deterministic offset. No external call in request path. Redis cache only on measured need, key includes filters/permissions, short TTL and invalidation on changes. Search engine later if Korean morphology/scale warrants; DB authoritative.

## AI 확장
SQL tools for dates, eligibility fields, price & statistics. RAG for approved guideline PDFs/rules; source, version, page, chunk ID. Hybrid BM25/vector+reranker if needed; rebuild indexes only when source changed. AI must cite original and timestamp; treat retrieved text as untrusted. Tools read-only, parameterized query, bounded result count, auth, cost caps; no raw generated SQL execution. Ask when eligibility uncertain. No claims beyond evidence.

## 운영/보안
- HTTPS, CORS allowlist, CSRF for cookie-based mutation, secure HttpOnly SameSite cookie session or vetted OAuth flow; no homegrown auth crypto. RBAC reader/admin plus scoped club owner/operator/scorer/member/guest. Check membership and scope for every club endpoint and stream; revocation; no club-role elevation to system admin.
- Validate input, SQL parameterization, URL allowlist and SSRF controls for collectors, HTML sanitization, CSP, secrets in environment. No open arbitrary URL fetch; no tokens in logs.
- Data minimization, retention/deletion policy, consent and takedown process; logs redact personal data. Admin audit and source correction workflow.
- Local/dev/staging/prod separation, synthetic seed, migration dry run and rollback/backup, least privilege DB roles. Periodic backups + restore test.
- Metrics: API latency/error, collection lag/failures, source errors, dedup candidates, score event lag, reconnect, queue lag, delivery errors. Alert on sustained failures; health/ready checks.
- Initial targets (benchmark before commitments): cached/list API p95 < 500ms at 20 concurrent users in staging, score display within 2s of internal commit under healthy SSE; source delays separate. No guarantee of true point-by-point without feed.

## Club service boundary
Club sessions are user-created first-party data, not external collectors and not official tournaments. clubs module owns membership, sessions, participants, draw versions & planner. club_matches owns occupancy/score workflow, result confirmation and standing projections; reuse pure scoring rules, event/outbox and stream transport with separate namespaces/authorization. Server state published atomically; row version/constraints protect concurrent score writes and draw edits. See docs/09-CLUB-PLAY.md. No external license dependency for self-entered club scores; authentication, consent and access tests are still release gates. Club authorization, private-by-default, invite expiration, redacted audit, deactivation and stream revocation mandatory.
