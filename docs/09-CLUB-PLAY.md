# 09. ShuttleOne Club — 동호회 그룹 편성 및 자체 경기 운영

Status: proposed design, 2026-12-27 KST. Feature explicitly requested by product owner. P1 핵심 독립 서비스로 전국 대회, 용품 비교와 함께 개발한다. 직접 주최하는 동호회 내부 경기와 외부 협회 대회는 데이터 및 권한을 분리한다.

> 2026-12-28: 로그인 없이 운영자 한 명이 쓰는 범위를 먼저 만들었다. 만든 것과 미룬 것은 [ADR 016](adr/016-single-operator-clubs.md)에 있고, 아래는 전체 설계다.

## 1. 제품 목표
동호회 정기 모임에서 운영자가 회원/게스트 참가자를 등록하고, 실력·급수·인원·코트 수에 맞춰 파트너, 팀, 그룹, 상대, 경기 순서 및 코트를 편성한다. 참가자는 휴대폰에서 내 경기/파트너/대기 순서, 경기 결과를 보고 기록한다. 단순한 랜덤 제비뽑기를 넘어 운영자가 경기 수를 공평하게 배정하고 대기 시간을 관리하는 기능.

## 2. 사용자 흐름
1. 동호회 만들기(이름, 지역, 공개 여부, 관리자), 초대 링크 또는 가입 신청.
2. 정기 모임 개설(날짜/시간/체육관, 코트 수, 예상 경기 시간, 경기 방식, 점수 규칙).
3. 회원 참석 체크/게스트 등록, 실력 등급은 클럽 내부 자체 기준이며 공식 급수와 구분. 체크인 완료 참가자 roster 확정.
4. 경기 방식 선택:
   - 빠른 매칭: 복식/단식 한 라운드의 파트너 및 상대를 랜덤 또는 균형 편성.
   - 로테이션: 매 라운드 파트너와 상대를 교체, 경기 수와 휴식 균형.
   - 고정팀 조별리그: 2인 복식팀 편성, 그룹 분할, 같은 조 팀끼리 순차 대결.
   - 자체 토너먼트: 고정팀 싱글 엘리미네이션 또는 조별리그→본선 (P2 확장).
5. 편성 미리보기, 운영자 드래그/교체/수동 편성, 제약 위반 표시, 선택한 seed 기록. 확정 및 게시하면 참가자에게 알림.
6. 코트/라운드별 대기열 확인, 경기 시작, 경기 종료 후 코트 반납, 다음 경기 호출. 실제 경기 시간 지연과 예정 시각 구분.
7. 스코어러 또는 참가자가 점수를 등록/제출, 필요 시 상대 확인, 운영자가 분쟁 처리/확정/정정. 라이브 모드 또는 결과만 기록 설정.
8. 확정된 결과로 개인/팀 승패·득실·경기수 및 자체 순위, 파트너별 기록 표시. 공지된 순위 기준/동률 처리 적용. 다음 모임으로 복제(새 roster 및 seed), 이전 결과 보존.

회원가입한 참가자는 본인 상태를 확인하고 참석 신청할 수 있다. 회원이 아니어도 운영자가 별칭으로 게스트를 추가할 수 있으나 연락처 수집이 필수는 아니다. 링크 비공개 기본; 회원 로그인이 없는 단순 편성 도구는 후속으로 검토, 초기에는 운영자 인증 필수.

## 3. 요구사항/우선순위/인수 기준
| ID | 기능 | 우선순위 | 완료 기준 |
|---|---|---|---|
| CL01 | 동호회 생성/회원 관리 | P1 | 소유자·운영자·회원·게스트 구분, 가입/초대/탈퇴, 클럽별 데이터 격리 |
| CL02 | 정기 모임/참가 체크인 | P1 | 참석/불참/미정, 게스트, 코트수, 시간, 종목/경기수/규칙 설정; 동일 인원 중복 금지 |
| CL03 | 자동 팀 편성 | P1 | 랜덤 seeded, 균형, 수동, 고정 파트너 옵션; 참가자 중복 및 4명 미만 처리 |
| CL04 | 라운드 로테이션 & 코트 배정 | P1 | 대기 인원, 경기수 차이 최소화, 파트너/상대 반복 최소화, 코트·동일 시간 참가자 충돌 금지 |
| CL05 | 조별리그/팀 대진표 | P1 | 그룹별 round-robin, 팀마다 대전 1회, BYE 처리, 그룹별 확정 순위 |
| CL06 | 경기 점수 입력/확정/수정 | P1 | 인증된 권한 범위 내 입력, 멱등성, version 충돌, 점수 규칙/정정 감사, 내 경기만 제출 |
| CL07 | 모임 보드·실시간 갱신 | P1 | 다음 경기, 대기/진행/종료, 점수/순위, SSE 재접속 및 지연 표시, 결과 기록 모드 |
| CL08 | 경기 이력 및 통계 | P1 | 확정 결과 기준 참가/승패/승률/득실, 취소 제외; 개인/팀 및 회차별 통계, 동호회 내부 공개 |
| CL09 | 자체 토너먼트 | P2 | 4/8/16팀 등의 KO, 조별→본선, BYE/승자와 downstream 정정 검증 |
| CL10 | 추가 운영 | P2 | 동호회 검색, 공개 게스트 모집/파트너 매칭, QR 체크인, 자체 ELO, 운영 공지/알림, 모임 복제 |
| CL11 | 분쟁/개인정보 | P1 | 결과 정정 사유와 이력, 접근 제어, 유효기간 있는 초대, 공개 범위 및 탈퇴 처리 정책 |

## 4. 화면과 UX
- /clubs : 내 동호회/공개 동호회 검색(공개 동의된 클럽만); 생성 및 가입.
- /clubs/[clubId] : 모임 일정, 회원(권한별 공개), 공지, 통계.
- /clubs/[clubId]/members : 운영자의 승인/역할/등급/회원 상태 관리.
- /clubs/[clubId]/sessions/new : 날짜/코트/모드/규칙/경기수 설정.
- /clubs/[clubId]/sessions/[sessionId] : 출석, 편성, 코트 보드, 결과, 순위.
- /clubs/[clubId]/sessions/[sessionId]/draw : 로스터, 모드, 고정 파트너/분리 조건, seed, 미리보기, 확정, 재편성; 편성 이유/실력차/경기수/대기 공개(필요 최소한).
- /clubs/[clubId]/sessions/[sessionId]/matches/[matchId] : 점수 입력/세트, 담당 코트, 참여자 확인, 정정. 1점 증가 클릭 또는 최종점수 입력. 큰 버튼과 모바일 터치 오입력 방지. 네트워크 실패 시 서버 확인된 상태만 표시하고 재시도.
- /clubs/[clubId]/sessions/[sessionId]/board : 코트별 실시간 대기열/다음 경기. 운영자가 시작·종료, 참가자는 읽기 전용. 큰 화면 모임용 보드와 모바일 내 경기 필터.
- /clubs/[clubId]/statistics : 모임별/개인/고정팀, 경기 결과 확정만 집계.
- 공통: 참가자 별칭, 나의 경기 강조, 색상 외 상태 label. 직접 운영한 결과는 '셔틀원 동호회 경기' label; 공식 협회 결과 아님. 공개 홈/검색엔 미노출 기본. 출석/점수 공개 범위에 따른 API 필터 적용.

## 5. 자동 편성 및 로테이션 알고리즘 (실행 가능 설계)
초기에는 Python deterministic seeded pseudorandom + greedy/iterative search. OR-Tools/CP-SAT는 측정된 복잡도가 필요할 때. 최적 해를 보장하지 않는다는 점을 UI 안내. 입력과 알고리즘 버전, seed, 확정된 계획을 저장해 재현. 단일 generation request에 동시 갱신 방지; 여러 초안 보관 가능.

입력: checked_in participant ids, skill rating optional(내부 급수 라벨과 변환 기준 명시), format SINGLES/DOUBLES, active courts C, desired rounds R, group size, mode RANDOM/BALANCED/ROTATION/FIXED_ROUND_ROBIN/KNOCKOUT, hard constraints(고정 파트너/같은 팀 불가, 참가 가능한 라운드), soft constraints(파트너/상대 반복 최소, 경기수 및 휴식 균형, 실력차 최소). 정책상 필요할 때 성별/복식 유형을 참가자가 직접 설정하고, 이름으로 추정하지 않는다.

Hard constraints:
- 경기 한 개에 정확한 인원(단식 1+1, 복식 2+2) 및 동일 인원 중복 금지.
- 동일 라운드 참가자 중복 금지, 코트당 예약 한 경기.
- checked_in and available participants only; 고정 파트너/분리/복식 유형 등 설정된 제약 위반 결과 반환 금지.
- 불가능한 제약은 사유와 해결 제안(코트/라운드 변경, 고정 조건 완화, 인원 추가), 자동으로 완화하지 않는다.
- 4명 미만 복식은 생성 불가 안내, 단식은 별도 선택. 남는 인원은 대기 목록; 유령 참가자/가짜 경기/자동 패배 부여 금지.

Soft objective (ROTATION/BALANCED):
- 먼저 각 참가자 경기수 편차 및 최대 대기 라운드 최소화; 이후 파트너 반복 횟수/상대 반복 횟수·팀 실력 합 차이 최소화.
- seed로 tie-break, 미확인 rating은 별도 UNKNOWN; 평균 대입으로 균형 보장 주장 금지. 운영자가 급수/밸런스 정책 선택.
- 예: 12명, 복식, 2코트, 3라운드 → 각 라운드 8명 경기·4명 대기, 24 player-slots → 제약 없는 경우 1인 2경기 가능. 테스트에서 해당 목표 충족. 제약이 추가되면 infeasible 또는 미충족 soft 목표 명시. 10명, 2코트, 한 라운드 → 8명 경기, 2명 대기.
- fixed partner: 참가자 2인씩 매칭 후 조별리그. 팀 N개 라운드로빈은 N(N-1)/2 경기; 홀수 팀은 BYE 슬롯. 6팀을 3팀 두 조로 나누면 조별 3경기씩 총 6경기(본선 제외).
- 그룹 배분: 균등 인원 우선, 등급 기반 분산 가능(예: 순위 serpentine) + seed; 수동 조 이동 전 preview validate.
- 일정: round slots planned start (timezone-aware); 코트 사용 시간을 넘기면 경고, 예상 경기 시간 기준. 실시간 대기열 별도, 현재 점유 코트와 진행 중 참가자 lock으로 시작 중복 금지.
- 재편성은 DRAFT 또는 미시작/미확정 경기만 변경. 시작/완료 경기 immutable plan references; 회원 불참은 미래 경기만 재편성, 변경 이력/알림. 결과 정정은 별도 이벤트.

Reference pseudocode:
```text
generate(session_version, roster, constraints, seed):
    assert eligible, constraints satisfiable (or return diagnostics)
    plan = deterministic_planner(roster, courts, rounds, seed)
    if mode == FIXED_ROUND_ROBIN:
        create balanced fixed teams / groups
        generate pairings once per group (round-robin)
        assign court slots without conflicts
    else:
        for round in rounds:
            prioritize least-played / longest-rested
            enumerate or sample feasible lineups / pairings
            choose lowest objective with stable seed tie-break
    validate_all_hard_constraints(plan)
    return draft(version, metrics, seed, plan)
publish(draft_id, expected_session_version):
    lock session
    require operator permission, roster unchanged
    validate again, create immutable plan version + matches atomically
    emit outbox event and update version
```

## 6. Logical data model (separate from imported tournament data)
Use club_id scoping in authorization queries, FK constraints and indexed composite keys. Do not copy private club data into external tournaments tables. Shared scoring rules, validation, event transport and standings calculation via pure domain services; separate aggregate & source authority.

```mermaid
erDiagram
 CLUB ||--o{ CLUB_MEMBERSHIP : has
 CLUB ||--o{ CLUB_INVITE : issues
 CLUB ||--o{ CLUB_SESSION : hosts
 CLUB_SESSION ||--o{ SESSION_PARTICIPANT : registers
 CLUB_SESSION ||--o{ CLUB_COURT_SLOT : allocates
 CLUB_SESSION ||--o{ CLUB_DRAW_VERSION : plans
 CLUB_DRAW_VERSION ||--o{ CLUB_GROUP : contains
 CLUB_DRAW_VERSION ||--o{ CLUB_TEAM : contains
 CLUB_TEAM ||--o{ CLUB_TEAM_MEMBER : includes
 SESSION_PARTICIPANT ||--o{ CLUB_TEAM_MEMBER : participates
 CLUB_SESSION ||--o{ CLUB_MATCH : schedules
 CLUB_MATCH ||--o{ CLUB_MATCH_SIDE : has
 CLUB_MATCH ||--o{ CLUB_GAME : records
 CLUB_MATCH ||--o{ CLUB_SCORE_EVENT : revises
 CLUB_MATCH ||--o{ CLUB_SCORE_SUBMISSION : confirms
```

| Table | Core fields / constraints |
|---|---|
| clubs | id, owner_user_id, name, region_id, visibility PRIVATE default, status, created_at, version |
| club_memberships | club_id, user_id, role, status, display_name, internal_grade nullable, rating nullable, joined_at; unique(club_id,user_id); preserve authorized record identity on leave |
| club_invites | id, club_id, token_hash, expires_at, max_uses, used_count, revoked_at, created_by |
| club_sessions | id, club_id, title, venue_text or facility_id, start_at, end_at, mode, format, ruleset_id, court_count, rounds, visibility, status, active_draw_id, version |
| session_participants | id, session_id, membership_id nullable, guest_alias nullable, user_id nullable (authorized), RSVP, checked_in_at, availability, skill_snapshot; unique(session_id,membership_id) where not null; guest identity generated not inferred |
| club_draw_versions | id, session_id, version, roster_hash, seed, algo_version, configuration_snapshot, status DRAFT/PUBLISHED/SUPERSEDED, metrics, created_by, created_at |
| club_groups | id, draw_id, group_label, order, standing_rules |
| club_teams | id, draw_id, group_id nullable, label, fixed_or_round_specific |
| club_team_members | team_id, session_participant_id, seat; unique(team_id,participant_id), valid cardinality |
| club_court_slots | id, session_id, court_label, round_index, planned_start_at/end_at; unique(session_id,court_label,round_index) |
| club_matches | id, session_id, draw_id, court_slot_id nullable, round, status, score_state, result_type, winner_side nullable, version, started_at/finished_at; unique active allocation; no source record for own games |
| club_match_sides | match_id, side A/B, team_id or explicit slot/feed reference; unique(match_id,side), team and match scoped same session |
| club_games | match_id, game_number, score_a, score_b, status, version; unique(match_id,game_number) |
| club_score_submissions | id, match_id, submitted_by, side, score_snapshot, state, idempotency_key, version, created_at |
| club_score_events | event_id, match_id, version, event_type, payload, actor_id, occurred_at, correction_reason; unique(match_id,version), audit |
| club_stat_projections (optional) | session_id/club_id, participant_id, result_revision, games, wins, losses, points_for/against; rebuildable from confirmed results |
| club_notifications | reuse alert/outbox delivery with club scope and eligibility |

Club session lifecycle DRAFT→OPEN→LOCKED→ACTIVE→COMPLETED; CANCELLED terminal with reason. Before publish, LOCKED roster. Allow organizer controlled reopen of pending session with version bump. Match lifecycle SCHEDULED/READY/IN_PROGRESS/FINISHED/CANCELLED/RETIRED/BYE. Keep separate score_state UNSUBMITTED/SUBMITTED/DISPUTED/CONFIRMED; live provisional score not confirmed. Rank only confirmed results, cancelled excluded, BYE stats rule explicit.
DB constraints: compare version and row lock for mutations, no concurrent active court or participant match. Use transaction-scoped occupancy records with unique participant/court per session; release upon terminal. Verify membership/role at every endpoint, never trust client club/session id. No mixing of foreign club IDs, guard against IDOR.

## 7. API contract (under /api/v1; draft)
| Method / path | Responsibility |
|---|---|
| POST /clubs | create club, owner role |
| GET /clubs, GET /clubs/{club_id} | my/public clubs, member-scoped detail |
| POST /clubs/{club_id}/invites | operator create invitation, expiration, limits |
| POST /club-invites/accept | consume invite token atomically, rate limit |
| GET /clubs/{club_id}/members | role-filtered members |
| PATCH /clubs/{club_id}/members/{membership_id} | change status/role/internal rating, owner transfer guard |
| POST /clubs/{club_id}/sessions | create session |
| GET /clubs/{club_id}/sessions/{session_id} | details, version and capabilities |
| POST /clubs/{club_id}/sessions/{session_id}/rsvp | member responds for self |
| POST /clubs/{club_id}/sessions/{session_id}/participants | operator guest/check-in management |
| PATCH /clubs/{club_id}/sessions/{session_id}/participants/{id} | update attendance/availability |
| POST /clubs/{club_id}/sessions/{session_id}/draws | generate draft, idempotency key, expected_version |
| PATCH /clubs/{club_id}/sessions/{session_id}/draws/{draw_id} | edit draft with validation |
| POST /clubs/{club_id}/sessions/{session_id}/draws/{draw_id}/publish | atomic versioned publish |
| GET /clubs/{club_id}/sessions/{session_id}/matches | list round/court/member |
| GET /clubs/{club_id}/sessions/{session_id}/stream | authorized SSE snapshots/replay, per-session scope |
| POST /clubs/{club_id}/sessions/{session_id}/matches/{match_id}/start | operator/scorer assignment, occupancy lock |
| POST /clubs/{club_id}/sessions/{session_id}/matches/{match_id}/score | authorized scorer submits set/point snapshot, idempotency key + expected_version |
| POST /clubs/{club_id}/sessions/{session_id}/matches/{match_id}/confirm | opposing participant confirmation or operator override evidence |
| POST /clubs/{club_id}/sessions/{session_id}/matches/{match_id}/correct | operator, reason, new revision and audit |
| GET /clubs/{club_id}/sessions/{session_id}/standings | confirmed results + tie-break rule + revision |
| GET /clubs/{club_id}/statistics | authorized personal/team/session stats |

Example draft input (synthetic):
```json
{
  "mode": "ROTATION",
  "format": "DOUBLES",
  "court_count": 2,
  "rounds": 3,
  "seed": 2712,
  "expected_version": 4,
  "constraints": {"avoid_repeat_partners": true, "balance_match_count": true},
  "rules": {"games_to_win": 1, "target_points": 21, "win_margin": 2, "cap": 30}
}
```
Rule values are examples only, not universal. Server validates rules and participant availability. Idempotency key reused with same body returns original result; different body conflict 409. Optimistic updates require expected_version; stale returns 409 and current version/reference. POST routes use authenticated server-generated club/session timestamps. Response never exposes invite token hashes or private user identifiers outside authorized scope. Stream shares infrastructure in 04 but separate namespace/channel. Read snapshot+cursor consistently; authorization checked on reconnect and while memberships change.

## 8. Scoring, rankings, permissions
- roles OWNER (transfer/delete/role policy), ADMIN/OPERATOR (roster, draw, start, final correction), SCORER (assigned session/match), MEMBER (read permitted data, RSVP, own match submit/confirm), GUEST (limited assigned view only if explicit grant). Roles are club-scoped; no elevated system admin by club role. Owner role cannot be removed without transfer.
- Invite link token hash stored, expiry/revocation/use-count, no contact list import by default. Anonymous guests are participant records, scoring by authorized scorer unless explicitly linked/authorized. Default private club and session.
- On-court score: keyboard/touch increment or final score snapshot, expected_version and idempotency. Opponent confirm or assigned operator finalizes; disagree→DISPUTED. Official club ranking excludes provisional results. Forced operator confirmation/correction reason recorded, replay projections. Keep original score event immutable; correction of already-played successor match needs human review.
- For single-session ranking define explicitly: wins descending, point difference descending, points scored descending; tie remains shared rank unless configured rule resolves. For fixed teams group standings use configured policy (wins/head-to-head/points ratio etc. only if configured) with tie-break explanation, no silent fallback. Unequal games may rank by win rate with minimum game count and display sample size; do not mix ranking policies.
- 12 participants, 2 courts, 3 rounds example (A–L aliases) displayed as 2 courts per round, 4 on bench; no fake personal data. Final schedule exactly two rounds per participant if feasible.
- Track win rate = confirmed wins/eligible completed matches; include denominator. Cancellations and unplayed BYE excluded by default; walkover rules explicit. Store stat scope and distinction from official competitive ranking.
- Privacy: membership-only default, user approval before public display, no cross-club stats unless authorized, optional internal skill display, personal account deletion/retention/anonymization policy, audit access role. Withdrawn memberships can't establish new stream, active connections revoked/short auth recheck; avoid sending private payload after membership revocation.
- Monitoring: generation duration, failed constraints, schedule conflicts, score revisions, disputed submissions, notification delivery, unauthorized attempts (redacted).

## 9. Tests / acceptance scenarios
- 4/5/8/10/12/15/20 participants, 1/2/3 courts; each active court has correct participant count, no participant double booking, waitlist shown, less than required → actionable error.
- Same roster/config/seed/algo_version produces same plan, random fairness and balance metrics recorded; manual changes validated; hard constraints cannot silently disappear.
- 12 members×2 courts×3 rounds = each member plays twice if no constraints; repeated partners reduced vs naive fixture (record measured comparison, not guaranteed). 6 fixed teams in two 3-team groups gives 6 group matches; no duplicate pairing.
- Absent after publication → future schedule changes only; finished match unchanged. Late join available from future round. Court running late does not double-book, manual reorder validated.
- unauthorized member outside club GET/PATCH/stream forbidden, member cannot edit another match, operator limited to own club, invite reuse after cap/expiry rejected, guest scope limited.
- Double submit same idempotency key, two scorers same version, opponent dispute, correction after confirmed/standings, state transition errors, score rule validations, SSE dropped/replay/permission revocation.
- E2E: create club → invite/check-in synthetic roster → generate → preview swap → publish → start matches → submit/confirm → standings update → next round and stats. Separate fixture for external tournament ensures club score never mutates imported data.
- Before production: source ownership/privacy check for external fixture, private membership permissions verified, no demo scorer/test generators in production. Do not claim tests pass before implementing/running.

## 10. Delivery sequence
After basic auth and shared match primitives: CL01/02 → CL03/04 → CL05 → CL06/07 → CL08/11. P2 CL09/10. Each feature one bounded PR, commit scope club/match/score as documented. External feed approval is not a dependency for own club operations; launch club functionality independently after auth/security/testing release gate.
