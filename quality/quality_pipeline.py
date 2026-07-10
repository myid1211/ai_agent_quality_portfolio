"""
quality_pipeline.py
전체 품질 평가 파이프라인을 실행하는 배치 스크립트입니다.

흐름:
1) quality/test_cases.json 로드
2) 각 테스트케이스에 대해 service_agent(모의 챗봇)로 답변 생성
3) rule_validator로 1차 규칙 검증
4) judge_agent로 AI 품질 평가(정확성/근거성/유용성/안전성)
5) 결과를 취합하여 report_generator로 JSON/CSV/Markdown 리포트 생성
"""
import json
import sys
from pathlib import Path

import httpx

QUALITY_DIR = Path(__file__).resolve().parent
ROOT_DIR = QUALITY_DIR.parent
for _p in (ROOT_DIR, ROOT_DIR / "app"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import config
from config import TEST_CASES_PATH
import service_agent
import rule_validator
import judge_agent
import report_generator


def load_test_cases() -> list:
    with open(TEST_CASES_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def _check_server_available() -> None:
    """http 모드 시작 전, FastAPI 서버가 응답하는지 미리 확인해 실패를 빨리 알립니다."""
    try:
        response = httpx.get(f"{config.API_BASE_URL}/health", timeout=5.0)
        response.raise_for_status()
    except httpx.HTTPError as e:
        raise RuntimeError(
            f"FastAPI 서버({config.API_BASE_URL})에 연결할 수 없습니다.\n"
            f"  -> 'uvicorn app.main:app --reload' (또는 docker compose up)로 "
            f"서버를 먼저 실행한 뒤 다시 실행하세요."
        ) from e


def _get_answer_via_http(question: str) -> dict:
    """실행 중인 FastAPI 서버의 /chat을 실제 HTTP로 호출합니다."""
    url = f"{config.API_BASE_URL}/chat"
    try:
        response = httpx.post(url, json={"question": question}, timeout=30.0)
        response.raise_for_status()
    except httpx.HTTPError as e:
        raise RuntimeError(
            f"FastAPI 서버({config.API_BASE_URL}) 호출에 실패했습니다: {e}"
        ) from e

    body = response.json()
    return {
        "rule_based_chatbot_answer": body["rule_based_chatbot_answer"],
        "ai_chatbot_answer": body["ai_chatbot_answer"],
    }


def get_chat_answer(question: str) -> dict:
    """config.QUALITY_PIPELINE_MODE에 따라 답변을 얻는 방식을 분기합니다."""
    if config.QUALITY_PIPELINE_MODE == "http":
        return _get_answer_via_http(question)
    return service_agent.get_answer(question)


def run_pipeline() -> list:
    test_cases = load_test_cases()
    results = []

    judge_mode = "실제 OpenAI API" if config.USE_REAL_LLM_JUDGE else "모의(mock) 평가"
    if config.QUALITY_PIPELINE_MODE == "http":
        answer_mode = f"실행 중인 FastAPI 서버 HTTP 호출 ({config.API_BASE_URL})"
        _check_server_available()
    else:
        answer_mode = "service_agent 직접 호출 (서버 불필요)"

    print(f"[INFO] 답변 생성 방식: {answer_mode}")
    print(f"[INFO] judge_agent 평가 모드: {judge_mode}")
    print(f"[INFO] 총 {len(test_cases)}개의 테스트 케이스를 실행합니다.\n")

    for tc in test_cases:
        case_id = tc["case_id"]
        question = tc["user_question"]

        # 1) 챗봇 답변 생성
        answer_bundle = get_chat_answer(question)
        rule_based_chatbot_answer = answer_bundle["rule_based_chatbot_answer"]
        ai_chatbot_answer = answer_bundle["ai_chatbot_answer"]

        # 2) 규칙 기반 1차 검증
        rule_result_ai = rule_validator.validate(tc, ai_chatbot_answer)
        rule_result_rule_base = rule_validator.validate(tc, rule_based_chatbot_answer)

        # 3) AI Judge 2차 검증 (평가)
        eval_result = judge_agent.evaluate(tc, rule_based_chatbot_answer, ai_chatbot_answer, rule_result_ai)

        record = {
            "case_id": case_id,
            "category": tc["category"],
            "test_type": tc["test_type"],
            "user_question": question,
            "rule_based_chatbot_answer": rule_based_chatbot_answer,
            "ai_chatbot_answer": ai_chatbot_answer,
            "rule_validation": rule_result_ai,
            "evaluation_result": eval_result,
        }
        results.append(record)

        status = eval_result["overall_decision"]
        print(f"[{status}] {case_id} ({tc['category']}) - rule:{rule_result_rule_base['rule_status']} {rule_result_ai['rule_status']}")

    return results


def main():
    results = run_pipeline()

    report_generator.generate_all_reports(results)

    total = len(results)
    passed = sum(1 for r in results if r["evaluation_result"]["overall_decision"] == "PASS")

    if total:
        print(f"\n[완료] 총 {total}건 중 {passed}건 PASS ({passed / total * 100:.1f}%)")
    else:
        print("\n[완료] 실행된 케이스가 없습니다.")

    print("[완료] 결과 저장 위치:")
    print(f"  - {config.RESULT_JSON_PATH}")
    print(f"  - {config.RESULT_CSV_PATH}")
    print(f"  - {config.FINAL_REPORT_PATH}")
    print("\n[안내] 대시보드 실행: streamlit run dashboard/streamlit_app.py")


if __name__ == "__main__":
    main()
