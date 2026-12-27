# 05. Data Sources / Integration Register

> 2026-12-27에 데이터 확보 전략이 바뀌었다. 제공처별 최신 조사 상태와 약관 근거는 [DATA_SOURCE_POC.md](DATA_SOURCE_POC.md), 승인 절차는 [DATA_COLLECTION_STRATEGY.md](DATA_COLLECTION_STRATEGY.md)를 따른다. 아래 표의 승인 상태는 DB `policy_status` 기준이다.

조사 기준일: 2026-12-27 KST. 다음 URL은 공개 페이지에서 후보 데이터 유형을 확인한 것으로, API 스펙·서비스 제휴·재배포 허가를 확보했다는 뜻이 아니다. 자동 수집/저장/재사용 기본 비활성화. 실제 데이터 승인은 source별로 기록한다.

| ID | 후보 URL | 확인된 공개 기능 / 검토 대상 | 승인 상태 |
|---|---|---|---|
| bkplay | https://sfa.bkplay.kr/tournament/area/list.do | 지역별 대회 목록/상태/일정; 대진·시간표/경기 결과 기능은 공식 앱 설명 확인 | APPROVED (개인용, 로컬 전용) |
| bkplay-statistics | https://sfa.bkplay.kr/org/statistics/member.do?viewType=AGE | 시군구별 선수 수(연령, 성별)와 클럽 수. 이름 없는 집계 | APPROVED (개인용, 로컬 전용) |
| bkplay-app | https://play.google.com/store/apps/details?hl=ko&id=com.hustay.swing.d4b91c391568d4707b751e7380be96a8e | 대회 요강·참가·대진·결과 설명, 점수 단위 피드 여부 미확인 | NOT_CHECKED |
| badmintongame | https://www.badmintongame.co.kr/league.php?list=1 | 전국/지역 대회, 접수, 라이브스코어 표기 일부 대회 | APPROVED (개인용, 로컬 전용) |
| badmintongame-draw | https://www.badmintongame.co.kr/league.php?id=4421&tab=draw | 예선 조/조별 순위, 본선 라운드, 코트/시간, feeder 구조 공개 사례. 실제 데이터 복제 금지, 구조 참고만 | NOT_CHECKED |
| sponet | https://play.google.com/store/apps/details?hl=ko&id=com.osn.sponet | 대회 일정·실시간 대진·입상/종합 결과 앱 설명, 연동 조건/포인트 피드 미확인 | NOT_CHECKED |
| kba-results | https://result.sports.or.kr/BM/INF500_1.do | 전문체육 대회/경기 결과 등 | NOT_CHECKED |
| sports-portal | https://g1.sports.or.kr/stat/stat06.do | 등록 현황 및 목록, 개인정보는 별도 검토 | NOT_CHECKED |
| public-data | https://www.data.go.kr/data/15175270/fileData.do?recommendDataYn=Y | 시도별 경기인 등록 통계, 연간 갱신, 자료 정의·이용조건 확인 | NOT_CHECKED |
| ksoc-registrations | https://www.data.go.kr/data/15175270/fileData.do | 시도별 경기인 등록 현황 CSV. 이용허락범위 제한 없음, 2026-12-27 확인. 수집 중 | APPROVED |
| (등록 전) | https://www.data.go.kr/data/15161298/openapi.do | 전국 배드민턴 시설 현황 API. 이용허락범위 제한 없음, 인증키 필요 | NOT_CHECKED |
| (등록 전) | https://www.data.go.kr/data/15155668/standard.do | 전국대회정보 표준데이터 API. 인증키 필요, 제공기관 14곳 | NOT_CHECKED |
| badmintonmart | https://badmintonmart.com/ | 전문 용품 판매 페이지, 제휴 피드/허용 범위 문의 | NOT_CHECKED |
| badmintonmania | https://www.badmintonmania.co.kr/ | 라켓, 스트링, 셔틀콕 가격과 재고 | APPROVED (개인용, 로컬 전용) |
| badmintonmarket | https://www.badmintonmarket.co.kr/ | 라켓, 스트링, 셔틀콕 가격과 재고 | APPROVED (개인용, 로컬 전용) |
| regional | 시·도/시·군·구 배드민턴협회, 체육회, 지자체 | 대회 공지·시설/클럽, 개별 URL 조사 필요 | NOT_CHECKED |
| brands | 요넥스·빅터 등 공식몰/제조사 | 모델 코드·스펙·제품 자료, 정책 및 이미지 이용권 확인 | NOT_CHECKED |

네이버 개발자센터 기존 쇼핑 검색 API 종료 공지: https://developers.naver.com/notice/article/32564 (2026-07-31 종료 안내). 이관 안내 https://developers.naver.com/notice/article/32530 와 별개로 기존 쇼핑 API를 전제하지 말 것. 대체 제휴/허용 피드 조사 필요.

## 조사 기록 (2026-12-27, M0-05)
제공처 사이트에는 접속하지 않고 앱스토어와 정부 공지, 언론 보도만 확인했다. 이용 약관과 허용 범위는 확인하지 못했으므로 모든 제공처는 NOT_CHECKED를 유지한다.

| 대상 | 확인한 내용 | 근거 |
|---|---|---|
| bkplay | 앱 제공자가 대한배드민턴협회로 표시됨. 요강, 대진, 시간표, 경기 결과를 설명하며 실시간 점수 언급은 없음 | [App Store](https://apps.apple.com/lc/app/%EB%B0%B0%EB%93%9C%EB%AF%BC%ED%84%B4-%EB%8C%80%EC%A7%84%ED%91%9C-bkplay/id1672512654) |
| sponet | 앱 제공자는 (주)아워스포츠네이션. 실시간 대진표와 전자점수판 연동을 설명함. 외부 제공 여부는 미확인 | [App Store](https://apps.apple.com/kr/app/id1633037347) |
| 시·도 개편 | 2026-07-01 광주광역시와 전라남도가 폐지되고 전남광주통합특별시가 신설되어 17개에서 16개가 됨 | [행정안전부 공지](https://www.mois.go.kr/frt/bbs/type001/commonSelectBoardArticle.do?bbsId=BBSMSTR_000000000052&nttId=127039) |

- 시·도 공식 코드 번호는 공지의 첨부 파일로 대조하지 못해 `regions.province_code`를 비워 두었다. URL에는 자체 코드(`seoul` 등)를 쓴다.
- 개편 전 자료는 광주와 전남을 따로 표기한다. 과거 통계를 가져올 때 합산하거나 구분하는 기준이 필요하다(M5).

### 문의 문안 (운영자에게 보내기 전 검토)
> 안녕하세요. 배드민턴 대회 정보를 모아 원본 페이지로 연결하는 서비스 셔틀원을 개발하고 있습니다. 귀사가 공개하는 대회 정보를 이용할 수 있는지 문의드립니다.
> 1. 대회명, 일정, 장소, 접수 기간을 표시하고 원본으로 연결해도 되는지
> 2. 대진표와 경기 결과, 실시간 점수의 표시 가능 여부와 범위
> 3. 공식 API나 제휴 피드가 있는지, 요청 횟수 제한과 비용
> 4. 저장 기간, 출처 표기, 상업적 이용 조건
> 5. 참가자 이름 등 개인정보의 제외 기준

## 승인 체크리스트 (source마다 작성)
- 운영자/문의처, 이용 조건/공식 문서 URL, 확인 일자, 승인/계약 증빙 및 만료일.
- 접근 방법: 공식 API/제휴 feed/공개 라이선스 파일/manual; HTML 수집은 명시적으로 허용된 경우. 로그인이나 제한하는 페이지 접근 우회 금지.
- 허용 필드, 데이터 보관 기간, 캐시, 재배포, 상업 이용, 이미지·PDF 권리, 출처 표기 요구. 개별 선수/미성년자 정보 제외 원칙.
- API 실제 endpoint/method/auth/scope/page limits/rate limits/timeout/frequency/errors; secret은 문서/저장소에 기록 금지.
- 이벤트/스코어 granularities (schedule/bracket/result/game/point), 외부 ID/버전/updated_at, 수정/취소 표현, timezone. 샘플은 허용·익명화 또는 synthetic.
- 원본 갱신 주기/SLA, 데이터 충돌 시 권위, 저장 범위/삭제·정정 요청 방법.
- 승인 상태: NOT_CHECKED → REQUESTED → APPROVED/REJECTED/EXPIRED. capability별 승인. APPROVED만 config 기본 비활성화 해제 검토.
- 승인 없음: 출처 링크만 제공할지 검토, 수집 금지, 테스트 fixture와 관리자 등록으로 진행. robots.txt는 추가 신호일 뿐 이용 허락을 대체하지 않는다.
- 공개 링크에 기반하여 특정 공식 API가 존재한다고 가정하거나 endpoint를 추측해 실제 요청하지 말 것.

## 문서 및 개발 컨벤션 출처
- Claude Code 컨텍스트: https://support.claude.com/en/articles/14553240-give-claude-context-claude-md-and-better-prompts
- Claude Code 작동 방식: https://code.claude.com/docs/en/how-claude-code-works
- Conventional Commits v1.0.0: https://www.conventionalcommits.org/en/v1.0.0/
