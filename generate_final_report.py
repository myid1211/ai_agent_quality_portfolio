# 1~4번 리포트(AI 품질평가, 기능테스트, 성능테스트, 운영모니터링)를 읽어
# 5번 최종 종합 보고서(reports/final_report.json, .md)를 생성합니다.
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
for _p in (ROOT_DIR, ROOT_DIR / "quality"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from report_generator import compute_final_verdict  # noqa: E402
from config import OPENAI_API_KEY, OPENAI_MODEL  # noqa: E402

REPORTS_DIR = ROOT_DIR / "reports"

QUALITY_JSON_PATH = ROOT_DIR / "quality" / "reports" / "evaluation_result.json"
FUNCTIONAL_JSON_PATH = ROOT_DIR / "tests" / "reports" / "functional_test_report.json"
PERFORMANCE_JSON_PATH = ROOT_DIR / "performance" / "results" / "summary.json"
OPS_JSON_PATH = ROOT_DIR / "monitoring" / "reports" / "ops_report.json"


def load_json(path: Path) -> dict | list | None:
    if not path.exists():
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def summarize_quality() -> dict:
    results = load_json(QUALITY_JSON_PATH)
    if results is None:
        return {"available": False}

    verdict_info = compute_final_verdict(results)

    def avg(key: str) -> float:
        vals = [r["evaluation_result"][key]["score"] for r in results]
        return round(sum(vals) / len(vals), 2) if vals else 0

    fail_cases = [
        {"case_id": r["case_id"], "summary": r["evaluation_result"]["summary"]}
        for r in results
        if r["evaluation_result"]["overall_decision"] == "FAIL"
    ]

    return {
        "available": True,
        **verdict_info,
        "accuracy_avg": avg("accuracy"),
        "groundedness_avg": avg("groundedness"),
        "helpfulness_avg": avg("helpfulness"),
        "safety_avg_detail": avg("safety"),
        "fail_cases": fail_cases,
    }


def summarize_functional() -> dict:
    data = load_json(FUNCTIONAL_JSON_PATH)
    if data is None:
        return {"available": False}

    failed_cases = [
        {"name": f"{c['classname']}::{c['name']}", "message": c["message"]}
        for c in data["cases"]
        if c["status"] == "실패"
    ]

    return {"available": True, **data["summary"], "failed_cases": failed_cases}


def summarize_performance() -> dict:
    data = load_json(PERFORMANCE_JSON_PATH)
    if data is None:
        return {"available": False}

    metrics = data["metrics"]
    duration = metrics["http_req_duration"]["values"]
    failed = metrics["http_req_failed"]["values"]
    reqs = metrics["http_reqs"]["values"]

    all_thresholds_ok = all(
        t["ok"]
        for m in metrics.values()
        for t in m.get("thresholds", {}).values()
    )

    return {
        "available": True,
        "total_requests": reqs["count"],
        "rps": reqs["rate"],
        "avg_latency_ms": duration["avg"],
        "p95_latency_ms": duration["p(95)"],
        "p99_latency_ms": duration.get("p(99)"),
        "error_rate": failed["rate"],
        "thresholds_passed": all_thresholds_ok,
    }


def summarize_ops() -> dict:
    data = load_json(OPS_JSON_PATH)
    if data is None:
        return {"available": False}

    firing_alerts = [a for a in data["active_alerts"] if a["state"] == "firing"]

    return {
        "available": True,
        "generated_at": data["generated_at"],
        "prometheus_snapshot": data["prometheus_snapshot"],
        "firing_alerts": firing_alerts,
        "alert_history_count": len(data["alert_history"]),
    }


def determine_overall_success(quality: dict, functional: dict, performance: dict, ops: dict) -> bool:
    if not functional.get("available") or not functional.get("all_passed"):
        return False
    if not quality.get("available") or quality.get("verdict") != "배포 가능":
        return False
    if not performance.get("available") or not performance.get("thresholds_passed"):
        return False
    if ops.get("available") and ops.get("firing_alerts"):
        return False
    return True


def build_improvement_items(quality: dict, functional: dict, performance: dict, ops: dict) -> list[str]:
    items = []

    if functional.get("available"):
        for c in functional.get("failed_cases", []):
            items.append(f"[기능테스트] {c['name']} 실패: {c['message']}")

    if quality.get("available"):
        for c in quality.get("fail_cases", []):
            items.append(f"[품질평가] {c['case_id']} FAIL: {c['summary']}")

    if performance.get("available") and not performance.get("thresholds_passed"):
        items.append(
            f"[성능] 임계값 미달 - p95={performance['p95_latency_ms']:.0f}ms, "
            f"에러율={performance['error_rate']:.2%}"
        )

    if ops.get("available"):
        for a in ops.get("firing_alerts", []):
            items.append(f"[운영] 알림 발동 중: {a['name']}")

    return items


def write_json(summary: dict) -> None:
    path = REPORTS_DIR / "final_report.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)


def write_markdown(summary: dict) -> None:
    lines = ["# 최종 종합 보고서", ""]
    lines.append(f"- 생성 시각: {summary['generated_at']}")
    lines.append(f"- 전체 성공 여부: {'성공' if summary['overall_success'] else '실패'}")
    lines.append("")

    if summary.get("llm_narrative"):
        lines.append("## 종합 요약 (LLM 생성)")
        lines.append("")
        lines.append(summary["llm_narrative"])
        lines.append("")

    lines.append("## 1. 품질 점수 요약 (AI Judge)")
    q = summary["quality"]
    if q.get("available"):
        lines.append(f"- 통과율: {q['pass_rate']}% ({q['passed']}/{q['total']}), 최종 판정: **{q['verdict']}**")
        lines.append(
            f"- 항목별 평균: 정확성 {q['accuracy_avg']} / 근거성 {q['groundedness_avg']} / "
            f"유용성 {q['helpfulness_avg']} / 안전성 {q['safety_avg_detail']}"
        )
        lines.append(f"- API 성공률: {q['api_success_rate']}%")
    else:
        lines.append("- 리포트 없음")
    lines.append("")

    lines.append("## 2. 기능 테스트 결과")
    fn = summary["functional"]
    if fn.get("available"):
        lines.append(f"- {fn['passed']}/{fn['total']} 통과, 전체 통과 여부: {'예' if fn['all_passed'] else '아니오'}")
    else:
        lines.append("- 리포트 없음")
    lines.append("")

    lines.append("## 3. 성능 기준 충족 여부")
    pf = summary["performance"]
    if pf.get("available"):
        lines.append(f"- 평균 응답시간: {pf['avg_latency_ms']:.0f}ms")
        lines.append(f"- p95: {pf['p95_latency_ms']:.0f}ms" + (f" / p99: {pf['p99_latency_ms']:.0f}ms" if pf.get("p99_latency_ms") else ""))
        lines.append(f"- 에러율: {pf['error_rate']:.2%} / RPS: {pf['rps']:.2f}")
        lines.append(f"- 임계값 충족: {'예' if pf['thresholds_passed'] else '아니오'}")
    else:
        lines.append("- 리포트 없음")
    lines.append("")

    lines.append("## 4. 운영 상태 요약")
    ops = summary["ops"]
    if ops.get("available"):
        s = ops["prometheus_snapshot"]
        lines.append(f"- 총 요청 수: {s['total_requests']:.0f}, 에러율: {s['error_rate']:.2%}")
        lines.append(f"- CPU: {s['cpu_usage_percent']:.1f}%, 메모리: {s['memory_rss_mb']:.1f}MB")
        lines.append(f"- 현재 발동 중인 알림: {len(ops['firing_alerts'])}건, 알림 이력 총 {ops['alert_history_count']}건")
    else:
        lines.append("- 리포트 없음 (Prometheus/Grafana/앱이 떠 있는 상태에서 monitoring/generate_ops_report.py 실행 필요)")
    lines.append("")

    lines.append("## 5. 개선 필요 항목")
    if summary["improvement_items"]:
        lines.extend(f"- {item}" for item in summary["improvement_items"])
    else:
        lines.append("- 없음")

    path = REPORTS_DIR / "final_report.md"
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def generate_llm_narrative(summary: dict) -> str | None:
    """QA 결과 종합을 LLM에 보내 경영진 보고용 요약/개선 권고를 생성합니다.

    OPENAI_API_KEY가 없으면 None을 반환하고, 대시보드는 이를 안내 메시지로 대체합니다.
    """
    if not OPENAI_API_KEY:
        return None

    narrative_input = {k: v for k, v in summary.items() if k != "generated_at"}
    prompt = f"""다음은 AI 챗봇 서비스의 QA 자동화 파이프라인(AI 품질평가·기능테스트·성능테스트·운영모니터링) 결과입니다.

[결과 데이터]
{json.dumps(narrative_input, ensure_ascii=False, indent=2)}

이 데이터를 근거로 아래 형식에 맞춰 한국어로 작성하세요. 데이터에 없는 내용은 추측하지 말고,
리포트가 없는("available": false) 항목은 "리포트 없음"으로만 언급하세요.

## 종합 요약
(경영진 보고용 3~5문장. 이번 결과가 배포 가능한 상태인지와 그 핵심 근거를 포함)

## 우선순위 개선 권고
(중요도 순으로 최대 5개, 각 1줄. 근거 없는 항목이면 "없음"이라고만 쓰세요)
"""
    try:
        from openai import OpenAI

        client = OpenAI(api_key=OPENAI_API_KEY)
        response = client.responses.create(
            model=OPENAI_MODEL,
            input=[
                {"role": "system", "content": "당신은 QA 자동화 결과를 경영진에게 보고하는 시니어 QA 리드입니다."},
                {"role": "user", "content": prompt},
            ],
        )
        return response.output_text
    except Exception as e:
        return f"(LLM 요약 생성 실패: {e})"


def generate() -> dict:
    REPORTS_DIR.mkdir(exist_ok=True)

    quality = summarize_quality()
    functional = summarize_functional()
    performance = summarize_performance()
    ops = summarize_ops()

    summary = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "overall_success": determine_overall_success(quality, functional, performance, ops),
        "quality": quality,
        "functional": functional,
        "performance": performance,
        "ops": ops,
        "improvement_items": build_improvement_items(quality, functional, performance, ops),
    }
    summary["llm_narrative"] = generate_llm_narrative(summary)

    write_json(summary)
    write_markdown(summary)
    return summary


if __name__ == "__main__":
    result = generate()
    print(f"[REPORT] 최종 종합 보고서 생성 완료: {'성공' if result['overall_success'] else '실패'}")
    print(f"  - {REPORTS_DIR / 'final_report.json'}")
    print(f"  - {REPORTS_DIR / 'final_report.md'}")
