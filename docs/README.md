# AI 교육과정 안내 챗봇 — 품질관리 자동화 포트폴리오

교육과정 안내 챗봇의 답변을 생성하고, AI Judge로 품질을 평가하고, 그 결과를
리포트·대시보드·모니터링으로 이어지는 end-to-end 품질관리 파이프라인입니다.

## 아키텍처

```
사용자 질문 (테스트 케이스 입력)
        │
        ▼
FastAPI 기반 AI Agent (app/main.py) ── /health, /chat, /metrics
        │
        ▼
pytest 자동 테스트 (tests/)
        │
        ▼
AI Judge 평가 (app/judge_agent.py, LLM 기반 정확성/근거성/유용성/안전성 채점)
        │
        ▼
JSON·CSV·Markdown 리포트 (quality/report_generator.py → quality/reports/)
        │
        ▼
Streamlit 품질 대시보드 (dashboard/streamlit_app.py)
        │
        ▼
Prometheus 지표 수집 (app/metrics.py, monitoring/prometheus.yml)
        │
        ▼
Grafana 운영 모니터링 (monitoring/grafana_dashboard.json)
```

## 폴더 구조

| 폴더 | 역할 |
|---|---|
| `app/` | FastAPI 서비스(`main.py`), 답변 생성(`service_agent.py`), AI 평가(`judge_agent.py`), 지식베이스, 스키마, 로깅, 메트릭 |
| `quality/` | 배치 품질 평가 파이프라인(`quality_pipeline.py`), 규칙 검증, 리포트 생성, 테스트 케이스 정의 |
| `tests/` | pytest 자동화 테스트 (헬스체크/API/파이프라인/음성 케이스) |
| `dashboard/` | Streamlit 품질 대시보드 |
| `monitoring/` | Prometheus·Grafana 설정 |
| `performance/` | k6 부하 테스트 (예정, 아직 미실행 — `performance_report.md` 참고) |
| `docs/` | 포트폴리오 문서 |

## 실행 방법

### 1) 가상환경 준비
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```
`.env`에 `OPENAI_API_KEY`, `OPENAI_MODEL`을 설정합니다. 키가 없으면 규칙 기반
모의(mock) 답변/평가로 자동 전환되어 API 키 없이도 파이프라인 전체가 동작합니다.

### 2) FastAPI 서비스 실행
```powershell
cd app
uvicorn main:app --reload
```
- `GET  http://localhost:8000/health`
- `POST http://localhost:8000/chat`  (`{"question": "..."}`)
- `GET  http://localhost:8000/metrics`
- `http://localhost:8000/docs` (Swagger UI)

### 3) 품질 평가 배치 파이프라인 실행
```powershell
python quality/quality_pipeline.py
```
`quality/test_cases.json`의 케이스를 모두 실행하고 `quality/reports/`에
JSON·CSV·Markdown 리포트를 생성합니다.

기본값(`QUALITY_PIPELINE_MODE=direct`)은 `service_agent`를 파이썬 함수로 직접
호출하므로 서버 없이 동작합니다. 실제 운영 파이프라인(다이어그램)처럼 FastAPI
서버를 거쳐 Prometheus/Grafana에도 지표가 반영되게 하려면, **2)의 FastAPI
서버를 먼저 실행한 뒤** 아래처럼 실행하세요:
```powershell
$env:QUALITY_PIPELINE_MODE = "http"
python quality/quality_pipeline.py
```
서버가 떠 있지 않으면 실행 즉시 안내 메시지와 함께 종료됩니다. docker compose
네트워크 안에서 실행할 때는 `API_BASE_URL=http://app:8000`도 함께 설정하세요.

### 4) pytest 테스트 + 커버리지
```powershell
pytest --cov=app --cov=quality --cov-report=term-missing
```

기능 테스트 결과를 JSON/CSV/Markdown 리포트(통과·실패, 실패 케이스, 예외 메시지)로
남기려면 아래를 실행하세요. `tests/reports/`에 생성됩니다.
```powershell
python tests/generate_test_report.py
```

### 5) Streamlit 대시보드
```powershell
streamlit run dashboard/streamlit_app.py
```

### 6) Docker Compose (앱 + Prometheus + Grafana)
```powershell
docker compose up --build
```
- 앱: http://localhost:8000
- Prometheus: http://localhost:9090
- Grafana: http://localhost:3000 (admin / admin)

### 7) 로컬 바이너리로 Prometheus/Grafana 실행 (Docker 없이)

`monitoring/bin/`에 Windows용 Prometheus·Grafana가 이미 받아져 있어 Docker 없이도
실행할 수 있습니다. **주의: 포트 8000이 다른 프로세스에 이미 점유되어 있을 수
있으므로, 아래 예시는 8010을 사용합니다. 실제 사용 중인 포트에 맞게
`monitoring/bin/prometheus/prometheus-local.yml`의 `targets`를 맞추세요.**

```powershell
# 1) 앱 실행 (포트는 비어있는 것으로)
cd app
uvicorn main:app --port 8010

# 2) Prometheus 실행 (다른 터미널)
cd monitoring/bin/prometheus
./prometheus.exe --config.file=prometheus-local.yml --storage.tsdb.path=./data

# 3) Grafana 실행 (다른 터미널) - homepath는 반드시 절대경로로 지정
cd monitoring/bin/grafana-13.1.0
./bin/grafana.exe server --homepath="<이 폴더의 절대경로>"
```
- Prometheus: http://localhost:9090
- Grafana: http://localhost:3000 (admin / admin) — 데이터소스(Prometheus, uid=`Prometheus`),
  대시보드, 알림 규칙(`Chat High Latency p95`: p95 > 1초)이 자동 프로비저닝됩니다.
- 프로비저닝 오류(`data source not found` 등)가 나면 `monitoring/bin/grafana-13.1.0/data/grafana.db`를
  지우고 재시작하면 깨끗한 상태로 다시 프로비저닝됩니다.

### 8) 운영 모니터링 보고서 생성

앱·Prometheus·Grafana가 모두 떠 있는 상태에서 실행하면 요청수/에러율/CPU·메모리/
응답시간 추이(Prometheus)와 알림 이력(Grafana)을 `monitoring/reports/ops_report.{json,md}`로
저장합니다. (`orchestrate.py`를 쓰면 아래 9번처럼 자동으로 실행되므로 따로 돌릴
필요는 없습니다. 개별적으로 다시 스냅샷을 뜨고 싶을 때만 사용하세요.)
```powershell
python monitoring/generate_ops_report.py
```

### 9) 전체 파이프라인 한 번에 실행 (`orchestrate.py`, 권장 순서)

`orchestrate.py`는 pytest → AI Judge → k6 → 운영 모니터링 스냅샷 → 최종 리포트를
순서대로 실행합니다. **Prometheus는 과거 데이터를 소급해서 채워주지 않으므로,
pytest/k6가 만드는 트래픽을 잡으려면 이 스크립트를 실행하기 전에 Prometheus와
Grafana가 이미 떠 있어야 합니다.** 순서를 지키지 않으면 운영 모니터링 스냅샷의
응답시간 추이가 비어버립니다(연결 자체는 실패하지 않아도 데이터가 없는 상태).

```powershell
# 1) 앱 실행
cd app
uvicorn main:app --port 8000

# 2) 리포트 익스포터 실행 (다른 터미널) - reports/final_report.json을 Prometheus 지표로 재노출
python monitoring/report_exporter.py

# 3) Prometheus 실행 (다른 터미널, 7번 참고)
cd monitoring/bin/prometheus
./prometheus.exe --config.file=prometheus-local.yml --storage.tsdb.path=./data

# 4) Grafana 실행 (다른 터미널, 7번 참고)
cd monitoring/bin/grafana-13.1.0
./bin/grafana.exe server --homepath="<이 폴더의 절대경로>"

# 5) Streamlit 대시보드 (다른 터미널, 아무 때나 켜도 됨 - 파일을 매번 새로 읽어서 보여줌)
streamlit run dashboard/streamlit_app.py

# 6) 전체 파이프라인 실행
python orchestrate.py
```
`report_exporter.py`는 Prometheus/Grafana처럼 **상시 실행 프로세스**입니다 (windows_exporter와
같은 역할). `orchestrate.py`에는 포함되지 않으며, `reports/final_report.json`이 갱신될 때마다
자동으로 최신 값을 다시 노출합니다.

Grafana에 프로비저닝되는 대시보드 5종:
- **AI Agent Quality Portfolio - Ops Dashboard** (FastAPI 앱 지표)
- **Windows Host Monitoring** (System - CPU/메모리/디스크/네트워크)
- **Test Dashboard** (pytest 통과율/커버리지/실행시간)
- **Quality Dashboard** (AI 품질평가 점수 + 기능/성능 테스트 + 종합판정)
- **Operation Dashboard** (Prometheus/Exporter 상태 + Grafana 알림 목록)

Prometheus/Grafana 연결에 실패해도(둘 중 하나라도 안 떠 있어도) 운영 모니터링
스냅샷 단계만 건너뛰고 파이프라인은 끝까지 진행됩니다. pytest 실패는 즉시
중단(fail-fast)되고, AI Judge·k6·운영 모니터링은 크래시가 아닌 이상(점수 미달,
임계값 미달, 연결 실패 등) 중단 없이 리포트에만 기록됩니다.

## 배포 현황

- **실제 배포(Render)**: FastAPI 앱만 퍼블릭으로 배포되어 있습니다.
  → https://ai-agent-quality-portfolio.onrender.com/docs
- **로컬에서만 검증**: Prometheus/Grafana 모니터링 스택은 무료 PaaS의 리소스·영속성
  제약(디스크 필요, 다중 서비스 비용 등) 때문에 상시 배포하지 않고, `docker compose up`
  (6번 항목)으로 로컬에서 app+Prometheus+Grafana 통합 동작을 확인했습니다. 아래는 그
  확인 화면입니다.

## 로컬 모니터링 스택 스크린샷

`docker compose up` 또는 로컬 바이너리 실행(7번 항목) 후 아래 화면들로 정상 동작을
확인했습니다. (이미지는 `docs/images/`에 저장 후 아래 경로에 연결하세요.)

### Prometheus — Targets

`app` 타겟이 `UP` 상태로 정상 스크랩되는 것을 http://localhost:9090/targets 에서 확인.

![Prometheus targets](images/prometheus_targets.png)

### Grafana — Ops Dashboard

요청수/에러율/응답시간(p95) 등 실시간 지표. (대시보드 5종 목록은 9번 항목 참고)

![Grafana Ops Dashboard](images/grafana_ops_dashboard.png)

### Grafana — 알림 규칙

`Chat High Latency p95`(응답시간 p95 > 1초) 알림이 부하 테스트(k6) 중 트리거되는 것을 확인.

![Grafana Alert](images/grafana_alert.png)

## 관련 문서
- [test_plan.md](test_plan.md) — 테스트 전략과 커버리지
- [defect_report.md](defect_report.md) — 개발 중 발견된 결함 기록
- [performance_report.md](performance_report.md) — 성능 테스트 현황
- [final_quality_report.md](final_quality_report.md) — 최종 품질 판정 안내
