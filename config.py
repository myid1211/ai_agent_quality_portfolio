"""
config.py
- 프로젝트 경로 관리
- .env 파일 읽기
- API Key 읽기
- 결과 저장 폴더 자동 생성
"""
import os
from pathlib import Path
from dotenv import load_dotenv

# 프로젝트 루트 경로
BASE_DIR = Path(__file__).resolve().parent

# .env 파일 로드
load_dotenv(BASE_DIR / ".env")

# 주요 디렉토리 경로
QUALITY_DIR = BASE_DIR / "quality"
REPORTS_DIR = QUALITY_DIR / "reports"
DASHBOARD_DIR = BASE_DIR / "dashboard"

TEST_CASES_PATH = QUALITY_DIR / "test_cases.json"
RESULT_JSON_PATH = REPORTS_DIR / "evaluation_result.json"
RESULT_CSV_PATH = REPORTS_DIR / "evaluation_result.csv"
FINAL_REPORT_PATH = REPORTS_DIR / "final_quality_report.md"

# API 설정
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()

# judge_agent가 실제 OpenAI API를 사용할지 여부입니다.
# .env 에 OPENAI_API_KEY가 없으면 자동으로 규칙 기반 모의(mock) 평가로 전환되어
# API 키 없이도 파이프라인 전체가 동작합니다.
USE_REAL_LLM_JUDGE = bool(OPENAI_API_KEY)

# quality_pipeline이 챗봇 답변을 얻는 방식입니다.
# - "direct": service_agent.get_answer()를 파이썬 함수로 직접 호출 (서버 불필요)
# - "http"  : 실행 중인 FastAPI 서버(app/main.py)의 /chat에 실제 HTTP 요청
#             (Prometheus/Grafana에 실제 운영 지표로 반영하려면 이 모드가 필요합니다)
QUALITY_PIPELINE_MODE = os.getenv("QUALITY_PIPELINE_MODE", "direct").strip().lower()

# http 모드에서 호출할 FastAPI 서버 주소.
# 로컬에서 "uvicorn app.main:app --reload"로 띄운 기본 주소와 동일합니다.
# docker compose 네트워크 안에서 실행할 때는 API_BASE_URL=http://app:8000 로 설정하세요.
API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")


def ensure_directories():
    """결과 저장 폴더 등 필요한 폴더를 자동 생성합니다."""
    for d in (QUALITY_DIR, REPORTS_DIR, DASHBOARD_DIR):
        d.mkdir(parents=True, exist_ok=True)


ensure_directories()
