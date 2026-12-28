# 03. Data Model & API Contract

Draft, implementation must use migrations and OpenAPI; no claim these endpoints already work. IDs internal UUID, money KRW integer (>=0), score integer >=0, date timezone policy in CLAUDE.md. UTC observed_at. Null means unknown, not zero or empty. All exposed records have approved visibility.

## ERD (core)
```mermaid
erDiagram
 REGION ||--o{ TOURNAMENT : contains
 TOURNAMENT ||--o{ TOURNAMENT_SOURCE : has
 TOURNAMENT ||--o{ DIVISION : includes
 DIVISION ||--o{ STAGE : includes
 STAGE ||--o{ MATCH : schedules
 DIVISION ||--o{ ENTRY : contains
 ENTRY ||--o{ ENTRY_MEMBER : includes
 MATCH ||--o{ MATCH_SLOT : includes
 MATCH ||--o{ MATCH_GAME : includes
 MATCH ||--o{ SCORE_EVENT : revises
 STAGE ||--o{ GROUP_STANDING : reports
 BRAND ||--o{ PRODUCT : makes
 PRODUCT ||--o{ PRODUCT_VARIANT : has
 PRODUCT_VARIANT ||--o{ OFFER : listed
 STORE ||--o{ OFFER : sells
 OFFER ||--o{ PRICE_HISTORY : observes
 REGION ||--o{ ATHLETE_STATISTIC : counts
 REGION ||--o{ COURT : contains
 REGION ||--o{ CLUB : contains
 USER ||--o{ FAVORITE : saves
 USER ||--o{ ALERT_RULE : subscribes
```

## Entities (logical schema)
| Table | Essential columns and invariants |
|---|---|
| regions | id, parent_id nullable, code unique, name, province_code. Seed official region codes when verified. |
| sources | id, name, base_url, access_mode, enabled=false default, policy_status, capabilities, poll_interval_seconds, allowlisted_hosts, usage_scope OPEN/PERSONAL (PERSONAL runs only in local and test), policy_url and policy_checked_on (what the approval rests on), last_success_at. |
| dataset_releases | source_id, modified_on, file_sha256, row_count, fetched_at; unique(source_id, file_sha256). One row per version of a published file. |
| source_records | source_id, entity_type, external_id, origin_url nullable, observed_at, source_updated_at nullable, content_hash of the normalized item; unique(source_id, entity_type, external_id). No unapproved payload retention. |
| tournaments | id, title, is_synthetic, tournament_type AMATEUR/ELITE nullable, region_id nullable, organizer, venue, start_date, end_date, timezone, registration_open_on, registration_close_on, status_override, registration_status_override, rules_url, canonical_url, capabilities, merged_into_id nullable, updated_at. Each source feeds its own row; a merge hides one row behind another, so undoing it only clears merged_into_id. Registration is date-only; add a time column when a source supplies one. A synthetic title must start with `[데모] `. |
| tournament_sources | tournament_id, source_record_id (primary key), priority. |
| merge_candidates | first_id < second_id (unique pair), title_similarity, same_venue, status PENDING/APPROVED/REJECTED, merged_id, decided_at. A person decides; a decided pair is never proposed again. |
| venues/courts | venue id, address, lat/lon nullable, court id, venue_id, label, capacity/usage details optional. Court uniqueness scoped by venue. |
| divisions | tournament_id, discipline MS/WS/MD/WD/XD nullable, discipline_label, age_group, grade S/A/B/C/D/BEGINNER nullable, grade_label, eligibility_text, sort_order, ruleset_id nullable (M2); raw labels retained, source structure may differ. |
| draws | One event of an imported tournament, as its source showed it ([ADR 015](adr/015-draw-snapshots.md)): tournament_id, source_id, source_key (unique together), discipline nullable, discipline_label, label, sort_order, team_count, complete, origin_url, content_hash, observed_at (null until it is first read). Replaced as a whole when the source changes. |
| draw_entries / draw_standings / draw_matches | Children of a draw. Entry: position, club, number (when a club has several entries), placement; never a player name. Standing: group, rank and points as the source shows them. Match: stage GROUP/KNOCKOUT, round, status SCHEDULED/IN_PROGRESS/FINISHED/BYE, winner, two entries or placeholders, scores_a/scores_b, scheduled_at, venue, court. |
| *rulesets to group_standings below (planned)* | For matches that ShuttleOne runs itself (M3), not for imported tournaments. |
| rulesets | name, games_to_win, target_points nullable, win_margin nullable, cap nullable, tie_break_policy/source_reference, version; no assumed universal scoring rules. |
| stages | division_id, type GROUP/ELIMINATION/OTHER, order, label, source_key. |
| entries | division_id, display_name, source_team_ref, status, public_visibility; no ambiguous global person ID. |
| entry_members | entry_id, display_name nullable, authorized_profile_ref nullable, visibility; synthetic only before approval. |
| matches | stage_id, group_key nullable, round_label, round_order, court_id nullable, scheduled_at nullable, actual_start_at/end_at nullable, status, result_type, winner_entry_id nullable, official_result, version, updated_at. |
| match_slots | match_id, side A/B, entry_id nullable, feeder_match_id nullable, feeder_outcome WINNER/LOSER nullable, feeder_group_key/rank nullable, slot_kind DIRECT/GROUP_RANK/FEEDER/BYE/TBD. unique(match_id, side). Validate stage links and cycle absence. |
| match_games | match_id, game_number, score_a, score_b, status, version; unique(match_id, game_number). |
| score_events | event_id, match_id, version, source_id, external_event_id nullable, event_type, source_revision nullable, payload, occurred_at nullable, observed_at, correction_reason nullable; unique(match_id,version), source dedup key scoped as available. |
| group_standings | stage_id, group_key, entry_id, rank nullable, played, won, lost, games_for/against nullable, points_for/against nullable, official/source version. |
| athlete_statistics | source_id, release_id (newest release that contained the row), sport, category PLAYER/COACH, year, region_label as written, region_id nullable, male_count, female_count, person_count = male + female; unique(source_id, sport, category, year, region_label). Never add up two sources. |
| district_statistics | release_id, province_label, district_label (primary key together), region_id nullable, player_count = male + female, age_counts (JSON), club_count nullable. One full snapshot per day whose values differ; never sum across releases. |
| facilities (planned) | source_id, name, road_address, address, lat/lon, phone, weekday hours, closed_days, fee, court_count, kind, data_as_of. The API has no ID, so name + road address is the key and collisions are recorded. |
| products | category RACKET/STRING/SHUTTLECOCK, brand code, model_key (the name without brand, options and sales talk), name, is_synthetic; unique(is_synthetic, category, brand, model_key). Brand names and aliases are code (`products/words.py`), not a table, until they need editing without a release. |
| listings | a product page at one shop: source_id, external_id, category, title, url, shown_price and shown_sold_out (from the shop's list, to notice changes), brand_label, list_price, shipping_fee and free_shipping_from (null when not stated), observed_at, delisted_at; unique(source_id, external_id). |
| offers | one option of a listing: listing_id, product_id, option_label as written, strung/weight_class/grip_size/pack/color (null when not stated), price, in_stock, observed_at, removed_at; unique(listing_id, option_label, strung). A variant is not stored: it is the group of a product's offers with equal weight, grip, pack and strung. |
| price_history | offer_id, observed_at (primary key together), price, in_stock. A row only when either differs from before; offers.observed_at says how long the last one was confirmed. Never interpolate. |
| price_alerts | a target price on one variant: product_id, weight_class/grip_size/pack/strung as GET /products/{id} returned them (null means not stated, never any), target_price including shipping, notified_total (lowest price already reported, null while not reached); unique over product and options, nulls equal. No user_id until accounts exist (U01); it becomes part of alert_rules then. |
| price_alert_hits | one notification: alert_id, offer_id, total, reached_at, seen_at nullable. Written in the same transaction as the collected prices, under a row lock on the alert, only when total <= target and lower than notified_total. A fresh price above the target, or nothing to buy, resets notified_total. |
| users | id, provider subject/credential reference, created_at, role, status; email protected. |
| favorites | user_id, target_type, target_id; enforce referential integrity via typed associations or explicit validation. |
| alert_rules | user_id, target_type/id, event_type, threshold nullable, channel, enabled, last_sent_at. |
| notification_deliveries | rule_id, event_key, status, attempt, sent_at, error; unique(rule_id,event_key). |
| collection_runs | source_id, status RUNNING/SUCCEEDED/PARTIAL/FAILED/SKIPPED, started_at, finished_at, created/updated/unchanged/failed, retries, error_class. |
| outbox | event_id unique, entity_ref, event_type, payload, created_at, published_at, attempts. |
| audit_logs | actor, action, target, created_at. The actor is `local-admin` until accounts exist (M3); reason is added then. |

Tournament lifecycle is separate from registration: lifecycle UPCOMING/ONGOING/FINISHED/CANCELLED/UNKNOWN, registration NOT_OPEN/OPEN/CLOSED/UNKNOWN. Both are derived at query time from the dates and the current Korean date, so no job has to refresh them (`tournaments/queries.py`). Incomplete dates give UNKNOWN unless the known date already decides. An override column wins when the organizer announced something else, and a cancelled tournament is always CLOSED. Keep status conflicts for review.

Indexes: tournament(region_id,start_date), tournament(start_date,id), match(stage_id,scheduled_at), match(status,updated_at), source record unique; product normalized alias trigram, offer(variant_id,stock_status,listed_price), history(offer_id,observed_at desc), events(match_id,version), outbox(unpublished). Check EXPLAIN before adding redundant indexes.

## API surface (read endpoints)
| Method / path under /api/v1 | Purpose |
|---|---|
| GET /tournaments?q=&region=&from=&to=&status=&registration_status=&tournament_type=&grade=&discipline=&sort=&cursor=&limit= | Filter/page tournaments. Repeat a parameter for alternatives. Dates match by overlap; discipline and grade must match in one division. Returns items, total, next_cursor |
| GET /tournaments/{id} | detail with divisions, sources, capabilities, and conflicts between merged sources. The ID of a merged tournament returns the one it was merged into |
| GET /tournaments/{id}/draws | events of a tournament with placements and how many matches are finished; includes tournaments merged into it |
| GET /draws/{id} | groups with standings and matches, knockout rounds, placements, source link, observed_at |
| GET /tournaments/{id}/club-matches?club= | matches of the clubs whose name contains the text, by time; at most 300, `truncated` says when there are more |
| GET /tournaments/{id}/matches?division_id=&stage_id=&court_id=&status=&cursor= (planned) | schedule / live snapshots |
| GET /divisions/{id}/bracket (planned) | stages, slots, progression, feeder references |
| GET /divisions/{id}/standings (planned) | official or clearly labeled calculated standings |
| GET /matches/{id} (planned) | versioned score snapshot + metadata |
| GET /tournaments/{id}/live/stream (planned) | SSE (contract in 04), authorization for restricted view |
| GET /tournaments/{id}/results (planned) | official/provisional outcomes |
| GET /products?q=&category=&brand=&min_shops=&sort=&page=&limit= | normalized product search; items, total, brands with counts. lowest_total includes shipping and is null when shipping is unknown |
| GET /products/{id} | variants with their offers. `lowest` is decided within one variant that two shops sell, never for sold out offers, offers not seen for 7 days or unknown shipping |
| GET /products/{id}/prices | observed price changes for each offer |
| GET /price-alerts, GET /price-alerts/unseen | target prices with the best price now and the latest unseen notification; number of targets with one. Same protection as /admin |
| PUT /price-alerts | set or change the target price of one variant (product_id, options, target_price); 404 when the product has no such variant |
| POST /price-alerts/hits/{id}/seen, DELETE /price-alerts/{id} | mark a notification and earlier ones of its target as seen; delete a target |
| GET /players/statistics?year=&category= | yearly totals and the provinces of one year (latest by default) from the open file, split by sex. `comparable_from` marks a change in what was counted. 404 when nothing was collected |
| GET /players/statistics/districts?province= | players, clubs and ages for the country or one province from BKPLAY, with its districts and up to 30 daily snapshots. Personal source: 404 outside local and test |
| GET/POST /clubs, GET/DELETE /clubs/{id} | own clubs; one club with members, meetings and records (local only, [ADR 016](adr/016-single-operator-clubs.md)) |
| POST /clubs/{id}/members, PATCH/DELETE /clubs/{id}/members/{id} | add a list at once, edit, let go or take back; delete erases the name but keeps the results of others |
| POST /clubs/{id}/sessions, GET/DELETE .../sessions/{id}, PUT .../attendance, POST .../guests | a meeting, who is there |
| POST .../draws, POST .../draws/{id}/swap, POST .../draws/{id}/publish, DELETE .../draws/{id} | preview from a round on, trade two places, make it the matches, discard. Out-of-date `expected_version` is a 409 |
| POST .../matches/{id}/result | record, correct, cancel or clear a result; every change is kept in club_score_events |
| GET /courts?lat=&lon=&radius_km= | bounded nearby lookup (P2) |
| GET /me/favorites | own interest list |
| POST /me/favorites, DELETE /me/favorites/{id} | add/remove interest |
| POST /me/alerts, PATCH /me/alerts/{id}, DELETE /me/alerts/{id} | alert management |
| GET /admin/collection-runs | protected monitoring |
| GET /admin/sources, GET /admin/merge-candidates?status= | protected review lists |
| POST /admin/merge-candidates/{id}/approve, /reject or /reopen | protected decision; approve takes keep_id |
| GET, POST /admin/tournaments; GET, PUT, DELETE /admin/tournaments/{id} | protected, audited entries of the source `manual`; values are text and read like a file's cells; 409 for the same title and start date |
| POST /admin/tournament-imports?dry_run= | protected; the body is the .xlsx or CSV file (1 MB, 300 rows); a dry run, the default, only reports each row as created, updated, unchanged or invalid; an empty cell keeps the stored value |
| GET /admin/tournament-template | protected; empty .xlsx with the columns above and a guide sheet |
| POST /admin/sources/{code}/retry | bounded, audited job trigger |

Until accounts exist, /admin, /price-alerts and /clubs are served only with `SHUTTLEONE_LOCAL_ADMIN=true` in local or test, to a localhost host name and with the `X-ShuttleOne-Admin: 1` header. No anonymous mutation of external score. External organizer direct scoring is out of scope until separate authority exists. Authenticated club scoring is a separate first-party P1 domain with role-scoped API, versioned updates, submissions, dispute/confirmation and audit; details in 09-CLUB-PLAY.md. Admin correction is internal and audited; official external result not silently overwritten. Error shape { "error": { "code": "VALIDATION_ERROR", "message": "...", "request_id":"..." } }. Cursor deterministic ordering, max page size e.g.100. Return 400/422 validation, 401/403 auth, 404 unknown, 409 conflict, 429 throttle. GET read idempotent. UTC ISO-8601, date YYYY-MM-DD, version int; source dates precise only when supplied.

## Example synthetic result
```json
{
  "id": "demo-tournament-01",
  "title": "예시 배드민턴 대회",
  "start_date": "2027-02-06",
  "end_date": "2027-02-07",
  "timezone": "Asia/Seoul",
  "status": "UPCOMING",
  "registration_status": "OPEN",
  "data_mode": "DEMO",
  "capabilities": ["schedule", "bracket", "results", "demo_score"],
  "observed_at": "2026-12-27T11:00:00Z",
  "sources": []
}
```
Demo IDs are illustrative, production IDs UUID. Do not display demo as actual event. For synchronization include source_mode, freshness state, observed_at, source_updated_at nullable. Product current total only when shipping known; separate coupons/member discounts and bundle quantities, never compare incompatible options. All TBD contracts confirmed with tests during implementation.

## Club entity/API extension
Built so far (migration 0009, single operator): clubs, club_members, club_sessions, club_participants, club_draws, club_matches, club_match_players, club_score_events. The database refuses a person twice in one round and two matches on one court of a round.

See 09-CLUB-PLAY.md for normalized tables, constraints, and /clubs endpoints. Keep clubs, club_memberships, invites, sessions, participants, draw versions, groups, teams, match slots, club_matches, game/score events, confirmation, stats separate from imported tournament IDs. Reuse rules/outbox and score/standings pure functions where appropriate. Filter all API queries and SSE by authorized club/session; match ID alone grants no access. Confirmed only for rankings; provisional live displayed separately. Add migration and tests for cross-club access and unique active participant/court occupancy.
