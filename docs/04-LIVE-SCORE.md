# 04. Live Score & Tournament Engine

## 핵심 방향
외부 대회의 정보 통합이 우선이다. 대회별 원본이 제공하는 수준을 그대로 반영하고 스코어를 직접 생성하거나 추정하지 않는다. 외부 대회 주최자 직접 입력은 별도 선택 기능, 데이터 제휴 이후. 먼저 합성 fixture와 관리자 테스트용 시뮬레이터로 구현. 셔틀원이 직접 운영하는 동호회 점수는 회원/스코어러 권한 기반 P1 기능으로 포함, 별도 모듈/데이터/권한 및 stream scope(09-CLUB-PLAY.md).

## 외부 제공처 현황 (2026-12-27)
점수 단위 실시간 데이터를 공개 연동으로 제공하는 곳을 찾지 못했다. 전국배드민턴대회의 라이브 현황은 외부 페이스콕으로 연결되고, 스포넷은 앱에서만 제공하며, BKPLAY에서는 실시간 점수를 확인하지 못했다. 두 사이트의 웹 페이지에는 조별 순위, 본선 대진, 시간, 코트, 최종 점수가 있어 주기적으로 읽는다(PERIODIC, [ADR 015](adr/015-draw-snapshots.md)). 제휴 전까지 외부 대회는 PERIODIC, RESULT_ONLY 또는 UNSUPPORTED로 표시하고 LIVE를 쓰지 않는다. 아래 파이프라인은 동호회 자체 경기에 먼저 적용한다. 근거는 [DATA_SOURCE_POC.md](DATA_SOURCE_POC.md).

## 제공 모드 & 신선도
| mode | 의미 | UX |
|---|---|---|
| LIVE_FEED | 권한 있는 점수 단위 데이터 피드 | 진행 상태, 세트 점수, 갱신 시각 |
| PERIODIC | 허용된 주기적 스냅샷 | '주기 갱신', 실제 지연 가능성 |
| RESULT_ONLY | 종료 결과만 제공 | 실시간 탭에서 라이브 미지원 안내 |
| UNSUPPORTED | 대진/점수 미제공 | 원본 링크 및 미지원 |
| DEMO | 합성 데이터 | 모든 UI에 테스트 표시, 실제 알림 분리 |

freshness: FRESH / STALE / UNKNOWN, source별 SLA/허용 주기 기준. 초기 예시 poll interval의 3배 초과 시 STALE, 명시된 source lag에 맞춰 조정. DB의 마지막 poll 성공과 원본 score update를 따로 기록하며 점수 변화 없음 자체는 장애가 아니다. 연결 상태도 별도로 표시. 라이브 지원만으로 모든 대회의 포인트 단위 정보가 있다고 가정하지 않는다.

## 매치 상태
SCHEDULED → READY → IN_PROGRESS → FINISHED (normal).
별도 POSTPONED, CANCELLED, RETIRED, WALKOVER, BYE.
- READY/SCHEDULED 상태에서 경기 슬롯 미확정 가능.
- 결과 유형 NORMAL/WALKOVER/RETIREMENT/DISQUALIFICATION/BYE/CANCELLED/UNKNOWN. 부전승에 임의 점수 부여 금지.
- 진행 경기에는 확정 winner 없음; 종료 결과는 source 또는 승인된 스코어러가 제공. 정정은 새로운 revision으로 처리.
- 실제 규칙은 대회 요강에 따른다. 단세트 또는 다전제, 목표 점수, 듀스, 상한, 승리 조건을 ruleset으로 분리. 규칙이 확인되지 않은 집계는 provisional 또는 표시하지 않음.

## 토너먼트/조별리그
대회 → 종목/연령/급수별 division → stage(group/elimination) → match → slot/team/game. 조별리그 후 본선 이관 가능. 예선 조별 순위표는 진행 경기 포함 여부, 승/패, 득실, 동률 처리 등 원본 규칙과 출처 명시. 공식 순위 우선, 규칙 확인된 경우만 계산.
본선은 단순 배열이 아닌 feeder 관계 그래프로 표시. 각 side는 직접 확정 팀, 조 순위, 선행 경기 승자/패자, BYE 또는 TBD.
- 다음 경기 slot 자동 확정은 직접 운영하는 대회에만 적용. 외부 통합 서비스는 원본 확정 정보를 우선; 추론된 후보는 '예상'으로 구분하며 official로 저장 금지.
- 경기 정정 후 downstream 영향 파악. 이미 시작된 후속 경기에는 자동으로 참가자 덮어쓰기 금지, 검토 티켓/알림. feeder 순환 검사.
- 16강/8강/4강/결승 라벨은 데이터 기반; 부전승, 3~4위전, 기타 구조도 표시.
- 코트/경기 순번, 예정/실제 시각, 상태, 세트별 점수, 승자 및 공식/잠정 여부 제공.

## 이벤트 파이프라인
```mermaid
flowchart LR
 F[승인된 API / webhook / poll] --> A[Match collector]
 A --> V[검증 / 매핑 / 중복 방지]
 V --> T[DB transaction: snapshot + event + outbox]
 T --> P[Outbox dispatcher]
 P --> S[SSE / polling]
 S --> UI[경기 목록 / 대진 / 결과]
 P --> N[알림 dedup]
```
- 단일 트랜잭션에서 match의 버전 증가, games 및 score snapshot, score_event, outbox 저장. Row lock/optimistic version으로 동시 업데이트 충돌 방지.
- 동일 source event 재수신 무시. 외부 revision 있으면 그 순서를 사용, 없으면 신뢰할 수 있는 source_updated_at 또는 수집 run 순서 및 hash 활용. 서로 다른 source에 동일 version 가정 금지. 소스별 신뢰 우선순위로 권위 결정, 충돌 플래그.
- 늦게 도착한 오래된 snapshot이 최신 점수를 덮지 않도록 검증. 오히려 공식 정정에서 점수가 감소할 수 있으므로 단순 최대 점수 방식 금지. 명시적 정정은 revision/근거/감사로그와 함께 반영.
- match 내부 version은 단조 증가. 이벤트 전송용 stream ID는 별도 (예: outbox sequence). DB는 진실 원천; Redis Pub/Sub은 전달 용도이며 메시지 유실 대비 replay/snapshot.
- 알림 dedup 키 = rule_id + 의미 있는 match event key. 재시도 중복이나 정정 폭주 제한. 경기 시작/결과 확정/코트 바뀜 알림 위주, 매 점수 알림 지양.

## SSE API contract (초안)
서버→클라이언트 단방향 갱신이므로 HTTP SSE 적합. WebSocket은 양방향 직접 스코어 관리가 필요할 때만 검토.
- GET /tournaments/{id}/live/stream?division_id=... : text/event-stream, no-cache, reverse proxy streaming/buffering 설정, heartbeat 예시 15초(운영 설정에 맞춤), 연결 권한/제한.
- initial REST snapshot은 stream watermark를 포함. attach SSE with after=<watermark> (또는 Last-Event-ID 자동 재연결). 스냅샷 읽기와 watermark는 동일 DB snapshot으로 결정. 서버는 cursor 이후 이벤트를 replay하고 new events를 전달. 스냅샷/이벤트 사이 틈을 방지.
- match.version <= local version 무시, version gap이면 해당 match snapshot refetch; stream cursor는 데이터 범위에 따라 건너뛸 수 있음. 오래된 cursor를 replay할 수 없으면 reset 이벤트→전체 snapshot.
- SSE 단절 시 exponential+jitter 재연결, 3회 실패 이후 REST 폴링 등 점진적 fallback(예: 30초), 복구 시 SSE 우선, hidden tab 및 unmount에서 연결 정리.
- 동일 대회 구독자마다 외부 source fetch를 하지 않음. 서버는 bounded connections, timeouts, heartbeats, event retention. 다중 인스턴스 도입 시 pub/sub 및 재연결 replay.
- 외부 대회 직접 스코어 입력은 미구현. 자체 동호회에는 scoped score submission/confirm/correct API를 P1에서 구현. 테스트 generator는 dev에서만 사용, prod app에는 synthetic 이벤트 주입 API 노출 금지.

```text
id: 1042
event: match.updated
data: {"match_id":"demo-match-1","version":7,"status":"IN_PROGRESS","games":[{"game_number":1,"score_a":15,"score_b":12,"status":"IN_PROGRESS"}],"mode":"DEMO","observed_at":"2026-12-27T11:05:00Z","source_updated_at":null}
```

## 화면
- /live: 진행 중/예정/완료, 대회·코트·급수·종목, 데이터 지원 뱃지, 지연 상태, 마지막 갱신.
- /tournaments/[id]: 대진표(예선 조별/본선 라운드/시간표), 결과 탭. 라운드 선택, 가로 스크롤, 작은 화면 목록 대체.
- /matches/[id]: 팀 A/B, 세트별 게임 점수, 종료/부전승/정정 상태, 원본 링크, 관심 경기 등록.
- 득점이나 승자 색상뿐 아니라 label 텍스트 제공. 사용자가 보는 경기의 상태가 갑자기 변해도 위치/스크롤 보존.

## 테스트 및 완료 기준
- 4/8/16팀 토너먼트 fixture + 조별리그 + BYE + 미확정 슬롯, 오프라인/미지원 대회 fixture.
- 단세트 및 다전제, 듀스 등 규칙별 fixture; 알 수 없는 규칙에서는 검증 범위를 구조/음수 방지로 제한하고 공식 결과만 반영.
- Duplicate, out-of-order, stale, 정정 점수 감소, canceled, walkover, 경기 시간 변경, 연결 단절/재연결, expired cursor, 동일 시각 snapshot+feed 경쟁, 알림 dedup.
- 권한 없는 이벤트 공개 방지, 테스트 모드 생산 환경 차단, source 실패에 전체 서비스 유지.
- 합성 E2E: 스냅샷 15:12→16:12→경기 종료, 화면 갱신 및 대진 결과 반영. 실제 소스 연동 테스트는 권한/격리 승인 후.

## 동호회 실시간 점수 (CLUB_OWN 별도 mode)
회원제 클럽이 직접 운영하는 경기는 승인된 operator/scorer 및 참여자 권한에서만 기록이 가능하다. Imported external feeds와 데이터/이벤트/권한 scope 분리. 자체 경기 결과는 공식 대회 성적이 아니다. Club SSE도 동일 snapshot-version/outbox/replay 기반이되 private connection authorization/회수, provisional vs confirmed score_state, 정정과 통계 재집계가 필요. 09-CLUB-PLAY.md에서 상세 계약.
