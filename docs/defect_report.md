# 결함 리포트

FastAPI 전환 및 확장 작업(2026-07-07) 과정에서 발견하고 조치한 결함 기록입니다.

| ID | 결함 내용 | 심각도 | 발견 경위 | 조치 |
|---|---|---|---|---|
| DEF-001 | `app/main.py`가 `app/` 폴더로 이동하면서, 루트의 `config`와 `quality/`의 `rule_validator`·`report_generator`를 sys.path에서 찾지 못해 `ModuleNotFoundError` 발생 | 높음 (실행 자체 불가) | `python app/main.py` 직접 실행 시 즉시 크래시 확인 | `app/main.py`, `quality/quality_pipeline.py` 상단에 sys.path 보정 로직 추가 |
| DEF-002 | 존재하지 않는 `report_generator_ky` 모듈을 import — 인자 없이 실행하면 우연히 안 걸리고, 인자를 주면 `ImportError` 발생 | 중간 | 코드 리뷰 중 발견 (죽은 코드) | 미사용 분기 제거, `report_generator.generate_all_reports()`로 통일 |
| DEF-003 | `config.py`가 `data/test_cases.json`, 루트 `reports/`를 가리켰지만 실제 파일은 `quality/test_cases.json`, `quality/reports/`에 위치 — 경로 불일치로 파일을 찾지 못함 | 높음 | 실행 테스트 중 `FileNotFoundError` | `config.py`의 `TEST_CASES_PATH`, `REPORTS_DIR`을 `quality/` 기준으로 수정, `dashboard/streamlit_app.py`도 동일 경로로 동기화 |
| DEF-004 | 의존성(`fastapi`, `prometheus-client`)을 프로젝트 `.venv`가 아닌 전역 Python에 잘못 설치 | 낮음 (동작에는 무관, 환경 오염) | 사용자 확인 질문으로 발견 | 전역 설치분 제거, `.venv`에 재설치 후 재검증 |
| DEF-005 | `.env`의 `OPENAI_API_KEY`가 결제 한도 초과(HTTP 429 `insufficient_quota`) 상태 — 파이프라인 실행 시 7건 전부 FAIL로 기록됨 | 높음 (품질 지표 자체를 신뢰할 수 없게 만듦) | 실제 파이프라인 실행 결과 확인 | **해결됨 (2026-07-08)**: OpenAI 계정 쿼터 문제 해결 확인. 재실행 결과 7건 전부 PASS, `api_call_status: success` |
| DEF-006 | `service_agent.get_answer()`의 두 반환 경로가 서로 다른 키 이름(`rule_based_mock_answer` vs `rule_based_chatbot_answer`)을 사용 — 위협 질문이 아닌 일반 질문에서 `/chat` 호출 시 `KeyError`로 인한 500 에러 발생 | 높음 (일반 질문 처리 불가) | pytest 회귀 테스트(`test_negative_cases.py`) 실행 중 `KeyError` 발생으로 발견 | 반환 키를 `rule_based_chatbot_answer`로 전체 통일 (`service_agent.py`, `schemas.py`, `main.py`, `judge_agent.py`, `quality_pipeline.py`, `report_generator.py`, `dashboard/streamlit_app.py`, 관련 테스트) |

## 교훈
- DEF-001~003은 파일을 폴더별로 재배치하는 리팩토링 중 import 경로를 함께
  고치지 않아 발생했습니다. 구조를 바꿀 때는 반드시 **실행까지 검증**해야
  잡히는 유형의 결함입니다.
- DEF-006은 실제로 pytest 자동화 테스트가 있었기 때문에 발견할 수 있었습니다.
  수동 테스트(특정 질문 1~2개)만으로는 "위협 질문 경로"만 우연히 테스트하고
  넘어갔을 가능성이 높습니다 — 자동화된 회귀 테스트의 가치를 보여주는 사례입니다.
