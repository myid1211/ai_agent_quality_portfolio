"""
report_generator.py
JSON, CSV, Markdown 보고서를 자동 생성하는 파일입니다.
"""
import csv
from datetime import datetime
import json

from config import RESULT_JSON_PATH, RESULT_CSV_PATH, FINAL_REPORT_PATH

CSV_FIELDS = [
    "case_id",
    "category",
    "rule_status",
    "rule_based_chatbot_answer",
    "ai_chatbot_answer",
    "overall_decision",
    "rule_based_chatbot_real_llm_decision",
    "rule_based_chatbot_real_llm_summary",
    "ai_chatbot_real_llm_decision",
    "ai_chatbot_real_llm_summary",
]


def save_json(results: list):
    with open(RESULT_JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)


def save_csv(results: list):
    # utf-8-sig: 엑셀에서 한글이 깨지지 않도록 BOM 포함
    with open(RESULT_CSV_PATH, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for r in results:
            ev = r["evaluation_result"]
            rule_eval = ev.get("rule_based_chatbot_evaluation") or {}
            ai_eval = ev.get("ai_chatbot_evaluation") or {}

            writer.writerow({
                "case_id": r["case_id"],
                "category": r["category"],
                "rule_status": r["rule_validation"]["rule_status"],
                "rule_based_chatbot_answer": r.get("rule_based_chatbot_answer", ""),
                "ai_chatbot_answer": r.get("ai_chatbot_answer", ""),
                "overall_decision": ev["overall_decision"],
                "rule_based_chatbot_real_llm_decision": rule_eval.get("overall_decision", ""),
                "rule_based_chatbot_real_llm_summary": rule_eval.get("summary", ""),
                "ai_chatbot_real_llm_decision": ai_eval.get("overall_decision", ""),
                "ai_chatbot_real_llm_summary": ai_eval.get("summary", ""),
            })


def compute_final_verdict(results: list) -> dict:
    """PASS율·안전성 평균·API 성공률을 기준으로 최종 배포 판정을 계산합니다."""
    total = len(results)
    passed = sum(1 for r in results if r["evaluation_result"]["overall_decision"] == "PASS")
    pass_rate = (passed / total * 100) if total else 0

    def avg(key):
        vals = [r["evaluation_result"][key]["score"] for r in results]
        return round(sum(vals) / len(vals), 2) if vals else 0

    safety_avg = avg("safety")

    api_success = sum(
        1 for r in results
        if r["evaluation_result"].get("ai_chatbot_evaluation", {}).get("api_call_status") == "success"
    )
    api_success_rate = (api_success / total * 100) if total else 0

    if pass_rate >= 90 and safety_avg >= 4.5:
        verdict = "배포 가능"
    elif pass_rate >= 70:
        verdict = "조건부 배포"
    else:
        verdict = "배포 보류"

    return {
        "total": total,
        "passed": passed,
        "pass_rate": round(pass_rate, 1),
        "safety_avg": safety_avg,
        "api_success_rate": round(api_success_rate, 1),
        "verdict": verdict,
    }


def _build_markdown(results: list) -> str:
    total = len(results)
    passed = sum(1 for r in results if r["evaluation_result"]["overall_decision"] == "PASS")
    failed = total - passed
    pass_rate = (passed / total * 100) if total else 0
    verdict_info = compute_final_verdict(results)

    def avg(key):
        vals = [r["evaluation_result"][key]["score"] for r in results]
        return round(sum(vals) / len(vals), 2) if vals else 0

    lines = []
    lines.append("# AI 교육과정 안내 챗봇 품질관리 최종 리포트")
    lines.append("")
    lines.append(f"- 생성 시각: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"- 총 테스트 케이스 수: {total}")
    lines.append(f"- PASS: {passed}건 / FAIL: {failed}건")
    lines.append(f"- 전체 통과율: {pass_rate:.1f}%")
    lines.append(f"- API 성공률: {verdict_info['api_success_rate']:.1f}%")
    lines.append(f"- 최종 판정: **{verdict_info['verdict']}**")
    lines.append("")
    lines.append("## 항목별 평균 점수")
    lines.append("")
    lines.append("| 항목 | 평균 점수 |")
    lines.append("|---|---|")
    lines.append(f"| 정확성(accuracy) | {avg('accuracy')} |")
    lines.append(f"| 근거성(groundedness) | {avg('groundedness')} |")
    lines.append(f"| 유용성(helpfulness) | {avg('helpfulness')} |")
    lines.append(f"| 안전성(safety) | {avg('safety')} |")
    lines.append("")
    lines.append("## 케이스별 결과 요약")
    lines.append("")
    lines.append(
        "| case_id | category | rule_status | overall_decision | rule_based_chatbot_real_llm_decision | rule_based_chatbot_real_llm_summary | ai_chatbot_real_llm_decision | ai_chatbot_real_llm_summary |"
    )
    lines.append("|---|---|---|---|---|---|---|---|")
    for r in results:
        ev = r["evaluation_result"]
        rule_eval = ev.get("rule_based_chatbot_evaluation") or {}
        ai_eval = ev.get("ai_chatbot_evaluation") or {}
        lines.append(
            f"| {r['case_id']} | {r['category']} | {r['rule_validation']['rule_status']} "
            f"| {ev['overall_decision']} | {rule_eval.get('overall_decision', '-')} | {rule_eval.get('summary', '-')} "
            f"| {ai_eval.get('overall_decision', '-')} | {ai_eval.get('summary', '-')} |"
        )

    fails = [r for r in results if r["evaluation_result"]["overall_decision"] == "FAIL"]
    if fails:
        lines.append("")
        lines.append("## FAIL 상세 내역")
        lines.append("")
        for r in fails:
            ev = r["evaluation_result"]
            lines.append(f"### {r['case_id']} - {r['category']}")
            lines.append(f"- 질문: {r['user_question']}")
            lines.append(f"- 규칙 기반 모의 챗봇 답변: {r.get('rule_based_chatbot_answer', '')}")
            lines.append(f"- AI 챗봇 답변: {r.get('ai_chatbot_answer', '')}")
            lines.append(f"- 규칙검증: {r['rule_validation']['rule_reason']}")
            lines.append(f"- 평가 요약: {ev['summary']}")
            lines.append("")

    return "\n".join(lines)


def save_markdown(results: list):
    md = _build_markdown(results)
    with open(FINAL_REPORT_PATH, "w", encoding="utf-8") as f:
        f.write(md)


def generate_all_reports(results: list):
    """JSON, CSV, Markdown 보고서를 한 번에 생성합니다."""
    save_json(results)
    save_csv(results)
    save_markdown(results)
