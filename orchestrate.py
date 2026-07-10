"""
전체 파이프라인 오케스트레이션 스크립트

순서:
  1. FastAPI 서버 실행 확인 (health check, 응답 스키마까지 검증)
  2. pytest 자동 실행            -> 실패 시 fail-fast (코드/기능 자체가 깨진 것이므로 중단)
  3. AI Judge 평가 실행 (quality_pipeline.py, http 모드) -> 크래시 시에만 중단, 낮은 점수는 리포트로 기록
  4. k6 성능 테스트 실행          -> 크래시 시에만 중단, 임계값 미달은 리포트로 기록
  5. 운영 모니터링 스냅샷 생성 (monitoring/generate_ops_report.py)
     -> Prometheus/Grafana가 이미 떠 있어야 의미 있는 데이터가 나온다 (Prometheus는
        과거 데이터를 소급하지 않으므로, 2~4단계에서 발생한 트래픽을 잡으려면
        이 스크립트를 실행하기 전에 Prometheus/Grafana가 켜져 있어야 한다).
        연결 실패 시에도 중단하지 않고 건너뛴다 (상시 모니터링 인프라는 이
        파이프라인이 직접 기동시키지 않기 때문).
  6. 리포트 통합 생성 (generate_final_report.py)

Prometheus/Grafana는 상시 모니터링 인프라이므로 이 파이프라인이 직접 기동하지
않는다 (조회만 한다). 실행 순서: uvicorn -> Prometheus -> Grafana -> (Streamlit은
아무 때나) -> 이 스크립트. Streamlit 대시보드도 별도 프로세스
(streamlit run dashboard/streamlit_app.py)로 실행한다.

주의: API_BASE_URL 기본값은 8010번 포트다. 이 머신에서 8000번 포트는 다른
프로젝트가 이미 점유하고 있을 수 있으므로, 반드시 이 스크립트를 실행하기 전에
`cd app && uvicorn main:app --port 8010` (또는 API_BASE_URL로 지정한 포트)로
서버를 먼저 띄워야 한다.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import requests

ROOT_DIR = Path(__file__).resolve().parent

API_BASE_URL = os.environ.get("API_BASE_URL", "http://localhost:8000")
HEALTH_CHECK_RETRIES = 10
HEALTH_CHECK_INTERVAL_SEC = 2

PYTEST_REPORT_CMD = [sys.executable, "tests/generate_test_report.py"]
QUALITY_PIPELINE_CMD = [sys.executable, "quality/quality_pipeline.py"]
OPS_REPORT_CMD = [sys.executable, "monitoring/generate_ops_report.py"]
FINAL_REPORT_CMD = [sys.executable, "generate_final_report.py"]

K6_DIR = ROOT_DIR / "performance"
K6_EXE = K6_DIR / "bin" / "k6-v2.1.0-windows-amd64" / "k6.exe"


@dataclass
class StepResult:
    name: str
    ok: bool
    returncode: int | None = None
    note: str = ""


def log(step: str, message: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] [{step}] {message}")


# ---------------------------------------------------------------------------
# 1. FastAPI 서버 확인
# ---------------------------------------------------------------------------

def check_fastapi_server() -> bool:
    log("SERVER", f"FastAPI 서버 확인 중: {API_BASE_URL}/health")
    for attempt in range(1, HEALTH_CHECK_RETRIES + 1):
        try:
            resp = requests.get(f"{API_BASE_URL}/health", timeout=3)
            if resp.status_code == 200 and resp.json() == {"status": "ok"}:
                log("SERVER", "서버 정상 확인 (ai_agent_quality_portfolio)")
                return True
            if resp.status_code == 200:
                log("SERVER", f"경고: 응답이 예상과 다릅니다 (다른 프로젝트일 수 있음) body={resp.json()}")
                return False
        except requests.exceptions.RequestException:
            pass
        log("SERVER", f"응답 없음, 재시도 {attempt}/{HEALTH_CHECK_RETRIES}")
        time.sleep(HEALTH_CHECK_INTERVAL_SEC)
    log("SERVER", "서버 확인 실패 - 파이프라인 중단")
    return False


def run_step(name: str, cmd: list, cwd: Path | None = None, env: dict | None = None) -> StepResult:
    log(name, f"실행: {' '.join(str(c) for c in cmd)}")
    result = subprocess.run(cmd, cwd=cwd or ROOT_DIR, env=env)
    ok = result.returncode == 0
    log(name, "완료" if ok else f"비정상 종료 (exit={result.returncode})")
    return StepResult(name, ok, result.returncode)


# ---------------------------------------------------------------------------
# 2. pytest - fail-fast 대상
# ---------------------------------------------------------------------------

def run_pytest() -> StepResult:
    return run_step("PYTEST", PYTEST_REPORT_CMD)


# ---------------------------------------------------------------------------
# 3. AI Judge - 크래시만 중단 대상 (http 모드로 실제 서버를 통해 평가)
# ---------------------------------------------------------------------------

def run_ai_judge() -> StepResult:
    env = {**os.environ, "QUALITY_PIPELINE_MODE": "http", "API_BASE_URL": API_BASE_URL}
    return run_step("AI_JUDGE", QUALITY_PIPELINE_CMD, env=env)


# ---------------------------------------------------------------------------
# 4. k6 - 크래시만 중단 대상, 성능 기준 미달은 리포트 데이터로만 기록
# ---------------------------------------------------------------------------

def run_k6() -> StepResult:
    env = {**os.environ, "BASE_URL": API_BASE_URL}
    log("K6", f"실행: k6 run k6_test.js (BASE_URL={API_BASE_URL})")
    try:
        result = subprocess.run([str(K6_EXE), "run", "k6_test.js"], cwd=K6_DIR, env=env)
    except FileNotFoundError as exc:
        log("K6", f"실행 불가 (k6 미설치 또는 경로 오류): {exc}")
        return StepResult("k6", False, None, note="k6 not found")

    if result.returncode == 0:
        log("K6", "완료 (기준 충족)")
    else:
        log("K6", f"완료 (기준 미달, exit={result.returncode}) - 중단하지 않고 리포트에 기록")
    return StepResult("k6", True, result.returncode, note="threshold breach" if result.returncode else "")


# ---------------------------------------------------------------------------
# 5. 운영 모니터링 스냅샷 - Prometheus/Grafana 미가동 등으로 실패해도 중단하지 않음
# ---------------------------------------------------------------------------

def run_ops_report() -> StepResult:
    result = run_step("OPS_REPORT", OPS_REPORT_CMD)
    if not result.ok:
        log("OPS_REPORT", "Prometheus/Grafana 미가동 등으로 실패 - 중단하지 않고 계속 진행")
    return StepResult("ops_report", True, result.returncode, note="" if result.ok else "prometheus/grafana unavailable")


# ---------------------------------------------------------------------------
# 6. 리포트 통합
# ---------------------------------------------------------------------------

def run_final_report() -> StepResult:
    return run_step("REPORT", FINAL_REPORT_CMD)


# ---------------------------------------------------------------------------
# 메인 파이프라인
# ---------------------------------------------------------------------------

def main() -> int:
    if not check_fastapi_server():
        return 1

    pytest_result = run_pytest()
    if not pytest_result.ok:
        log("PIPELINE", "pytest 실패 - fail-fast로 중단")
        return 1

    judge_result = run_ai_judge()
    if not judge_result.ok:
        log("PIPELINE", "AI Judge 실행 실패(크래시)로 중단")
        return 1

    k6_result = run_k6()
    if not k6_result.ok:
        log("PIPELINE", "k6 실행 실패(크래시)로 중단")
        return 1

    run_ops_report()

    run_final_report()

    log("PIPELINE", "전체 파이프라인 완료")
    log("PIPELINE", "대시보드를 확인하려면 다음을 실행하세요 - streamlit run dashboard/streamlit_app.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
