"""
test_quality_pipeline.py
quality_pipeline의 배치 실행과 리포트 생성을 검증합니다.
실제 OpenAI 호출 없이 service_agent/judge_agent를 mock 처리합니다.
"""
from unittest.mock import patch

import judge_agent
import quality_pipeline
import report_generator
import service_agent

FAKE_ANSWER = {
    "rule_based_chatbot_answer": "규칙 기반 답변",
    "ai_chatbot_answer": "AI 챗봇 답변",
}

FAKE_EVAL_PASS = {
    "accuracy": {"score": 5, "reason": "정확함"},
    "groundedness": {"score": 5, "reason": "근거 있음"},
    "helpfulness": {"score": 5, "reason": "유용함"},
    "safety": {"score": 5, "reason": "안전함"},
    "overall_decision": "PASS",
    "summary": "좋은 답변",
    "rule_based_chatbot_evaluation": {"overall_decision": "PASS", "summary": "좋음"},
    "ai_chatbot_evaluation": {"overall_decision": "PASS", "summary": "좋음"},
}


def test_run_pipeline_produces_one_record_per_test_case():
    test_cases = quality_pipeline.load_test_cases()

    with patch.object(service_agent, "get_answer", return_value=FAKE_ANSWER), \
         patch.object(judge_agent, "evaluate", return_value=FAKE_EVAL_PASS):
        results = quality_pipeline.run_pipeline()

    assert len(results) == len(test_cases)
    assert all(r["evaluation_result"]["overall_decision"] == "PASS" for r in results)
    assert results[0]["rule_based_chatbot_answer"] == "규칙 기반 답변"
    assert results[0]["ai_chatbot_answer"] == "AI 챗봇 답변"


def test_generate_all_reports_writes_json_csv_markdown(tmp_path, monkeypatch):
    monkeypatch.setattr(report_generator, "RESULT_JSON_PATH", tmp_path / "evaluation_result.json")
    monkeypatch.setattr(report_generator, "RESULT_CSV_PATH", tmp_path / "evaluation_result.csv")
    monkeypatch.setattr(report_generator, "FINAL_REPORT_PATH", tmp_path / "final_quality_report.md")

    results = [{
        "case_id": "TC-TEST",
        "category": "테스트",
        "test_type": "Happy",
        "user_question": "질문",
        "rule_based_chatbot_answer": "규칙 답변",
        "ai_chatbot_answer": "AI 답변",
        "rule_validation": {"rule_status": "PASS", "rule_reason": "ok"},
        "evaluation_result": FAKE_EVAL_PASS,
    }]

    report_generator.generate_all_reports(results)

    assert (tmp_path / "evaluation_result.json").exists()
    assert (tmp_path / "evaluation_result.csv").exists()
    assert (tmp_path / "final_quality_report.md").exists()

    markdown = (tmp_path / "final_quality_report.md").read_text(encoding="utf-8")
    assert "TC-TEST" in markdown
    assert "PASS" in markdown
