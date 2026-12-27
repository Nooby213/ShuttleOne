# ADR 013: 개발 도구와 버전

- 상태: M0에서 채택 (2026-12-27)
- 배경: 설계 문서는 기술 스택만 정하고 버전은 착수 시 검증하도록 했다.
- 결정: Python 3.13과 uv, Node 24 LTS와 pnpm 10, PostgreSQL 18, psycopg 3. 정확한 버전은 `backend/uv.lock`, `frontend/pnpm-lock.yaml`, `compose.yaml`에 고정한다.

| 항목 | 고른 이유 | 고르지 않은 대안 |
|---|---|---|
| uv | Python 버전, 가상환경, lockfile을 한 도구로 관리 | pip-tools, Poetry |
| psycopg 3 | API의 비동기 접속과 Alembic의 동기 접속을 드라이버 하나로 처리 | asyncpg와 별도 동기 드라이버 |
| TypeScript 6.0 | typescript-eslint가 6.1 미만만 지원 | 7.1 |
| ESLint 9 | eslint-config-next가 쓰는 eslint-plugin-react가 10을 지원하지 않음 | 10 |

- 결과와 위험: ESLint 9는 지원이 끝났다. 개발 도구라서 서비스에는 포함되지 않는다.
- 다시 볼 조건: eslint-config-next가 ESLint 10과 TypeScript 7을 지원할 때.
