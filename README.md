# ShuttleOne (셔틀원)

배드민턴의 모든 것, 하나로. 전국 배드민턴 대회 정보와 동호회 경기 운영을 한곳에 모으는 서비스입니다.

> 개발 중인 데모입니다. 기본 설정에서 화면에 표시되는 정보는 모두 가상 데이터입니다. 실제 데이터는 이용 조건을 확인한 출처부터 수집합니다.

## 필요한 도구

- Docker (Compose 포함)
- [uv](https://docs.astral.sh/uv/) (Python 3.13은 uv가 설치)
- Node.js 24, pnpm 10

## 처음 실행하기

저장소 루트에서 시작합니다.

```bash
cp .env.example .env
docker compose up -d --wait

cd backend
uv sync --locked
uv run alembic upgrade head
uv run python -m app.seed
uv run python -m app.demo.load
uv run python -m app.collectors
uv run uvicorn --factory app.main:create_app --reload --no-access-log
```

uv 없이 pip를 쓰려면 Python 3.13 가상환경에서 `uv sync --locked` 대신 `pip install -r requirements.txt`를 실행하고, 나머지 명령은 `uv run`을 빼고 실행하세요. 이 파일에는 실행에 필요한 패키지만 있고 테스트 도구는 없습니다. `uv.lock`에서 만든 파일이므로 직접 고치지 말고, 의존성을 바꾼 뒤 `backend/`에서 다시 만드세요.

```bash
uv export --locked --no-dev --no-hashes --format requirements-txt -o requirements.txt
```

다른 터미널에서 웹을 실행합니다.

```bash
cd frontend
pnpm install --frozen-lockfile
pnpm dev
```

- 웹: http://localhost:3000
- 관리 화면: http://localhost:3000/admin (`.env`에서 `SHUTTLEONE_LOCAL_ADMIN=true`일 때만)
- API 문서: http://localhost:8000/api/v1/docs

가상 대회의 날짜는 불러온 날을 기준으로 만들어집니다. 시간이 지나 대회가 모두 끝난 것으로 보이면 `uv run python -m app.demo.load`와 `uv run python -m app.collectors`를 다시 실행하세요. 가상 출처에서 가져온 대회와 중복 결정은 이때 처음 상태로 돌아갑니다.

`.env`의 `POSTGRES_PORT`를 바꾸면 `SHUTTLEONE_DATABASE_URL`의 포트도 함께 바꿔야 합니다.

## 검사

백엔드 테스트는 이름이 `_test`로 끝나는 DB만 사용하고, 실행할 때마다 그 DB의 테이블을 지우고 다시 만듭니다. 처음 한 번만 만들어 주세요.

```bash
docker compose exec db createdb -U shuttleone shuttleone_test
```

| 위치 | 명령 |
|---|---|
| `backend/` | `uv run ruff check .` · `uv run ruff format --check .` · `uv run mypy` · `uv run pytest` |
| `frontend/` | `pnpm lint` · `pnpm format:check` · `pnpm typecheck` · `pnpm test` · `pnpm build` |

브라우저 테스트는 `SHUTTLEONE_LOCAL_ADMIN=true`로 API를 켜고 가상 대회를 불러온 상태에서 `frontend/`의 `pnpm build && pnpm test:e2e`로 실행합니다. 처음 한 번은 `pnpm exec playwright install chromium`이 필요합니다.

같은 검사가 GitHub Actions에서도 실행됩니다.

## 배포

나만 로그인하는 사이트를 [Render](https://render.com)와 [Neon](https://neon.com) 무료 서버에서 실행합니다. 이유와 한계는 [ADR 017](docs/adr/017-private-hosting.md)에 있습니다.

1. Neon에서 싱가포르 지역에 프로젝트를 만들고 연결 주소(`postgresql://...`)를 복사합니다.
2. Render에서 New > Blueprint로 이 저장소를 연결합니다. `SHUTTLEONE_DATABASE_URL`에 연결 주소를, `SHUTTLEONE_PASSWORD`에 새로 정한 12자 이상의 비밀번호를 넣습니다.
3. GitHub 저장소의 Settings > Secrets and variables > Actions에 같은 연결 주소를 `SHUTTLEONE_DATABASE_URL`로 넣습니다. 정기 수집(`collect.yml`)이 사용합니다.

그다음부터는 master에 합친 커밋이 GitHub Actions 검사를 모두 통과하면 자동으로 배포됩니다. 연결 주소와 비밀번호를 저장소, 이슈, 채팅에 적지 마세요. 배포된 사이트는 `SITE_PASSWORD=... deploy/check.sh <주소>`로 확인합니다.

## 구조

| 경로 | 내용 |
|---|---|
| `backend/app/core/` | 설정, DB, 로그, 오류 형식 |
| `backend/app/modules/` | 기능별 모듈 |
| `backend/app/collectors/` | 출처별 수집기와 중복 후보 찾기 |
| `backend/migrations/` | DB 변경 이력 |
| `frontend/src/` | 웹 화면 |
| `fixtures/synthetic/` | 가상 데이터 |
| `Dockerfile`, `render.yaml`, `deploy/` | 나만 보는 사이트의 배포와 정기 수집 |
| `docs/` | 요구사항과 설계 문서, [로드맵](docs/07-ROADMAP.md), [진행 상태](docs/08-CONTEXT.md) |

`uv run python -m app.collectors`가 수집 Worker이며, 이름을 지정하지 않으면 가상 출처만 실행합니다. `uv run python -m app.collectors ksoc-registrations`는 공공데이터포털에서 시도별 등록 현황을 가져옵니다.

`uv run python -m app.collectors bkplay badmintongame bkplay-statistics`는 실제 대회 일정과 시군구별 등록 현황을 가져옵니다. 그다음 `uv run python -m app.collectors bkplay-draws badmintongame-draws`가 저장된 대회의 대진표와 결과를 읽습니다. 요청 간격이 1초라 처음에는 몇 분에서 수십 분이 걸리고, 한 번에 120종목까지 읽으므로 남으면 다시 실행하세요. 선수 이름은 저장하지 않습니다. 이 출처들은 혼자 쓰는 용도로만 허용되어 로컬 환경과 나만 로그인하는 사이트에서만 실행되며, 수집한 데이터를 공개하거나 저장소에 올리면 안 됩니다. `.env`에서 `SHUTTLEONE_DATA_MODE=live`로 바꾸고 API를 다시 켜면 가상 데이터 대신 실제 대회와 등록 통계(`/players/statistics`)가 보입니다.

### 자동 수집

실제 출처를 주기에 맞춰 자동으로 가져오려면 `backend/`에서 둘 중 하나를 씁니다. 등록 통계는 하루 1회, 대회와 용품 가격은 하루 2회이고, 실패하면 1시간 뒤부터 간격을 늘려 다시 시도합니다.

- `uv run python -m app.collectors --watch`: 켜 두는 동안 10분마다 확인해 때가 된 출처만 실행합니다. 끄려면 Ctrl+C를 누릅니다.
- `uv run python -m app.collectors --due`: 때가 된 출처만 한 번 실행하고 끝납니다. cron이나 작업 스케줄러에 1시간 간격으로 등록해 씁니다.

`uv run python -m app.collectors badmintonmarket badmintonmania`는 두 쇼핑몰의 라켓, 스트링, 셔틀콕 가격을 모아 http://localhost:3000/products 에서 비교합니다. 조건은 위와 같습니다. 쇼핑몰에 부담을 주지 않도록 3초에 한 쪽씩, 한 번에 쇼핑몰마다 최대 300개 상품을 읽으므로 20분쯤 걸립니다. 처음에는 세 번 실행해야 모든 상품이 채워집니다.

상품 화면에서 옵션마다 목표 가격을 정하면, 가격을 새로 모을 때마다 확인해 배송비를 더한 가격이 목표 이하일 때 http://localhost:3000/products/alerts 와 메뉴의 알림 숫자로 알려 줍니다. 아직 로그인이 없으므로 `.env`에서 `SHUTTLEONE_LOCAL_ADMIN=true`로 바꾸고 API를 다시 켠 내 컴퓨터에서만 보입니다. 이메일이나 휴대폰으로는 보내지 않습니다.

### 동호회 경기

같은 설정(`SHUTTLEONE_LOCAL_ADMIN=true`)에서 http://localhost:3000/clubs 를 엽니다. 회원 명단을 한 번에 붙여 넣고, 모임에 나온 사람과 코트 수를 고르면 복식 대진을 짭니다. 점수를 적으면 순위와 회원별 기록이 나옵니다. 중간에 사람이 바뀌면 남은 라운드만 다시 짤 수 있습니다. 회원 이름은 내 컴퓨터의 데이터베이스에만 저장되며 저장소에 올리면 안 됩니다. 원본이 따로 없는 기록이므로 지우거나 DB를 초기화하기 전에 백업하세요.

출처별 상태는 [조사 문서](docs/DATA_SOURCE_POC.md)에 있습니다. 개발 규칙은 [CLAUDE.md](CLAUDE.md)에 있습니다.
