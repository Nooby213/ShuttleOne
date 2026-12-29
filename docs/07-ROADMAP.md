# 07. Roadmap / Task backlog

Planning assumption: one engineer working part-time, 16–22 weeks as a rough target (expanded club scope), subject to prioritization not a deadline. An official API is not a precondition; a checked permission to use the data is. Public data comes first, private providers follow their approval, and synthetic fixtures serve tests and development only. MVP release should clearly distinguish unsupported features and demos; no dummy data as real data.

| Milestone | Example time | Goal / Gate |
|---|---|---|
| M0 | weeks 1–2 | repository foundation, source verification, synthetic seeds, build/test/CI |
| M1 | weeks 3–5 | calendar, filters, detail, approved import or demo; stable source schema |
| M2 | weeks 6–8 | stage/entry/match/slots, bracket, standings, results; replay-ready live score demo |
| M3 | weeks 9–13 | core auth, club member/session/attendance, automatic draw, club scoring & standings |
| M4 | weeks 14–16 | product model/variant, offers, compare/search, price history |
| M5 | weeks 17–18 | favorites, alerts, player aggregates, admin |
| M6 | weeks 19–22 | authorized live feed if available, monitoring, deploy readiness, feedback |
| M7 | later | courts, public club recruitment, club knockout, advanced personal record, gear reviews, AI, organizer tooling |

## M0 — setup (first sprint)
- [x] M0-01 inspect existing repository, ask for choices if existing stack conflicts. Initialize monorepo only if needed; README, env example, ignore, docs.
- [x] M0-02 bootstrap frontend and backend; typed config, health endpoint, Docker Compose PostgreSQL; record locked versions and actual startup commands.
- [x] M0-03 migration baseline for regions/sources, seed 16 provinces (Gwangju and Jeonnam merged 2026-07-01); source registry approval state defaults disabled.
- [x] M0-04 error envelope, logging request ID, minimal tests; CI using disposable DB, lint and build.
- [ ] M0-05 source capability/permission investigations and evidence. No real data access without approval. Desk research is recorded in 05-SOURCES.md; asking the operators for permission remains.
- [x] M0-06 synthetic data generator and fixture documentation, staging/demo banner. Gate: clean setup commands verified, tests pass, no external requests.

## M1 — nationwide tournaments
- [x] T01/T02 schema and list/detail APIs, deterministic pagination, dates/KST filters, OpenAPI.
- [x] T03 collector interface, normalization, source identity, validation, upsert, hash, collection logs, merge candidate. Import two synthetic source fixtures and confirm 2→1 merge only after review.
- [x] T01 frontend responsive list/calendar, filters and labels; T02 detailed source links and last updated.
- [x] ADM01 source + duplicate/refetch UI with RBAC when available, otherwise local dev-only management. Done as local-only; real roles follow auth in M3.
- [ ] authorized single source integration only after approval; fallback demo. Acceptance: duplicate poll is idempotent, one source failure doesn't break list.

## D1 — real data (added 2026-12-27, before M2)
- [x] D1-01 source investigation and strategy documents: DATA_SOURCE_POC.md, DATA_COLLECTION_STRATEGY.md.
- [x] D1-02 POC with one public file: change detection, validation, upsert, release history (15175270).
- [ ] D1-03 facility API and national competition API once a service key is available.
- [x] D1-04 statistics page and scheduled refresh. Years before 2023 are shown apart, because the publisher has not explained the 2022/2023 break.
- [ ] D1-05 facility list page.
- [x] D1-06 admin tournament entry and file upload (.xlsx, CSV), so real tournaments appear without a provider's permission.
- [x] D1-07 BKPLAY and badmintongame collectors, for the owner's personal local use only; refuse to run elsewhere.
- [x] D1-08 badmintonmarket and badmintonmania prices under the same condition (feeds M4). Rackets, strings and shuttlecocks.

## M2 — brackets and live demo
Changed on 2026-12-28: imported draws are snapshots of the source ([ADR 015](adr/015-draw-snapshots.md)). The match engine with rulesets and a feeder graph moves to M3 (CL06), where ShuttleOne runs the matches.
- [x] T04/T05 draws, entries, standings and matches from BKPLAY and badmintongame, clubs only; synthetic draws for the demo.
- [x] API and pages for the draws of a tournament, one draw (groups, bracket, results) and the matches of one club.
- [ ] Check the markup of matches in progress on a real tournament day.
- [ ] T06 (with M3) match event revisions, transactional outbox, cursor, SSE replay+heartbeat+fallback, demo sender dev-only.
- [ ] unit integration E2E duplicate/out-of-order/correction/reconnect/downstream conflicts. Gate: demo explicitly labeled, no fabricated real scores.


## M3 — own club play (core, independent of external feed)
Order changed on 2026-12-28: the part one operator needs without a login came first ([ADR 016](adr/016-single-operator-clubs.md)).
- [x] M3-A member list, attendance and guests, seeded doubles rotation with level balance, preview and swap, publish, replan of unplayed rounds, final scores with correction history, standings, member records. Local only.
- [ ] M3-B fixed partners and fixed-team groups (CL05), singles, records by partner.

The items below stay open for what needs accounts, before anyone else uses the site.
- [ ] Core U01 auth/session/RBAC and cross-club access tests before mutations.
- [ ] CL01/02 club membership roles, expiring invitations, RSVP/check-in, guest alias, roster and session configuration.
- [ ] CL03/04 seeded random/balanced/rotation draw, fixed-partner & soft constraint metrics, court availability, waitlist, preview/swap, atomic publish and version validation.
- [ ] CL05 fixed-team round-robin groups, standings, shared rules and no duplicates.
- [ ] CL06/07 own match start/occupancy, score submission/confirmation/disputes/authorized correction, outbox + private SSE and live board, replay/permission tests.
- [ ] CL08/11 confirmed-only stats, privacy/revocation, event/audit retention; E2E 12 participants 2 courts 3 rounds → each plays twice where feasible; no overlap, no external tournament writes. 
- [ ] Gate: viable independent club MVP with auth, privacy, operator usability, scoring conflict & correction tests. Club results explicitly not official. External feed rights do not block release of own club if other release gates pass.

## M4 — shopping
- [x] S01 catalog and aliases, products/variants, source/store offers, validated money.
- [ ] S02 matching (done), admin review of unclear matches (open), compare compatible variant only; missing shipping and stock (done), coupons (not collected).
- [x] S03 price history, search UI, price graph. Target price alert is shown on the site only (/products/alerts); other channels are open.
- [ ] S04 confirmed brand specs, image rights. Gate: example matching of different titles without conflating PLAY/PRO or 3U/4U, stable performance.

## M5 — alerts and statistics
- [ ] U01 finish privacy/account deletion, favorite, alert settings (core auth already M3).
- [ ] T07/S03 triggers: event→outbox→delivery, idempotency, channel unsubscribe, error retry; no real notifications in test.
- [ ] A01 aggregate import, region/year trends and definition/updated date.
- [ ] Admin source status/merge/correction audit dashboard and real permission tests.

## M6 — release
- [ ] Decide authorized source(s) and actual data capabilities. Only approved sources enabled; no eligible live source means ship result-only + links, demo stays dev/staging.
- [ ] Score feed integration against verified samples, contractual rate limits/SLA; reconciliation and stale display. Load and reconnect tests.
- [ ] Staging review, logs, metrics, alerts, backup/restore, data retention, privacy review. Domain/TLS, deploy approval and rollback.
- [ ] README running instructions, architecture decisions, measured benchmarks, demo screenshots (synthetic label), known limitations. Feedback and backlog reprioritization.

## M7 — extension
P2 courts/PostGIS, public club/guest recruitment moderation, club knockout and advanced personal match analysis and equipment reviews. AI: route structured SQL tool and document RAG, evaluate retrieval citations, cost/latency/quality. P3 organizer direct scoring with scoped scorer role, audit and concurrent update conflict resolution, community/marketplace. No microservice extraction without measured need.

## Release gates
MVP gates: at least one authorized real data source for each marketed feature; no unsupported claims; otherwise publish only a clearly labeled prototype. Core tests, restore, permissions, external request rate, source correction path and user-facing freshness. Scope can change after user approval. No commitments to integrations before verification.
