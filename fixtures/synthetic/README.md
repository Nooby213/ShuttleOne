# 가상 데이터

`tournaments.json`은 모두 지어낸 대회다. 실제 대회, 단체, 선수와 관련이 없다.

- 모든 항목은 `demo-`로 시작하는 ID, `[데모]`로 시작하는 제목, `data_mode: "DEMO"`를 가진다. 스키마가 이를 강제한다.
- 사람 이름과 연락처는 넣지 않는다.
- 운영 환경은 `SHUTTLEONE_DATA_MODE=demo`로 시작되지 않는다.

파일을 직접 고치지 말고 생성기(`backend/app/demo/`)를 바꾼 뒤 `backend/`에서 다시 만든다. 테스트가 파일과 생성기의 일치를 확인한다.

```bash
uv run python -m app.demo > ../fixtures/synthetic/tournaments.json
```

같은 `--seed`와 `--date`는 항상 같은 결과를 만든다.
