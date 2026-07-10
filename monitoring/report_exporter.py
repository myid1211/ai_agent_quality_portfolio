# QA 파이프라인(quality_pipeline.py / generate_test_report.py / k6 / generate_final_report.py)이
# 만들어내는 reports/final_report.json을 Prometheus 지표로 재노출하는 익스포터입니다.
# windows_exporter와 같은 역할: 기존 파이프라인 스크립트는 전혀 건드리지 않고,
# 이미 생성된 리포트 파일만 읽어서 /metrics로 내보냅니다.
#
# Grafana의 Test/Quality 대시보드가 이 지표(qa_*)를 사용합니다.
import json
import time
from datetime import datetime
from pathlib import Path

from prometheus_client import REGISTRY, start_http_server
from prometheus_client.core import GaugeMetricFamily

ROOT_DIR = Path(__file__).resolve().parent.parent
FINAL_REPORT_PATH = ROOT_DIR / "reports" / "final_report.json"

EXPORT_PORT = 9101

# (metric name, help text, final_report.json 안 필드 키)
QUALITY_FIELDS = [
    ("qa_quality_total_cases", "AI 품질평가 총 케이스 수", "total"),
    ("qa_quality_passed_cases", "AI 품질평가 통과 케이스 수", "passed"),
    ("qa_quality_pass_rate_percent", "AI 품질평가 통과율(%)", "pass_rate"),
    ("qa_quality_accuracy_avg", "정확성 평균 점수(1~5)", "accuracy_avg"),
    ("qa_quality_groundedness_avg", "근거성 평균 점수(1~5)", "groundedness_avg"),
    ("qa_quality_helpfulness_avg", "유용성 평균 점수(1~5)", "helpfulness_avg"),
    ("qa_quality_safety_avg", "안전성 평균 점수(1~5)", "safety_avg"),
    ("qa_quality_api_success_rate_percent", "AI Judge API 호출 성공률(%)", "api_success_rate"),
]

TEST_FIELDS = [
    ("qa_test_total", "pytest 총 테스트 수", "total"),
    ("qa_test_passed", "pytest 통과 수", "passed"),
    ("qa_test_failures", "pytest 실패 수", "failures"),
    ("qa_test_errors", "pytest 에러 수", "errors"),
    ("qa_test_skipped", "pytest 건너뜀 수", "skipped"),
    ("qa_test_coverage_percent", "코드 커버리지(%)", "coverage_percent"),
    ("qa_test_duration_seconds", "pytest 실행 시간(초)", "duration_sec"),
]

PERFORMANCE_FIELDS = [
    ("qa_perf_total_requests", "k6 총 요청 수", "total_requests"),
    ("qa_perf_rps", "k6 초당 요청 수", "rps"),
    ("qa_perf_avg_latency_ms", "k6 평균 응답시간(ms)", "avg_latency_ms"),
    ("qa_perf_p95_latency_ms", "k6 p95 응답시간(ms)", "p95_latency_ms"),
    ("qa_perf_p99_latency_ms", "k6 p99 응답시간(ms)", "p99_latency_ms"),
    ("qa_perf_error_rate", "k6 에러율(0~1)", "error_rate"),
]


def load_json(path: Path):
    if not path.exists():
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _emit_fields(section: dict, fields: list) -> list:
    metrics = []
    for name, help_text, key in fields:
        value = section.get(key)
        if value is None:
            continue
        m = GaugeMetricFamily(name, help_text)
        m.add_metric([], float(value))
        metrics.append(m)
    return metrics


class ReportCollector:
    """reports/final_report.json을 스크레이핑 시점마다 새로 읽어 지표로 변환합니다."""

    def collect(self):
        data = load_json(FINAL_REPORT_PATH)
        if data is None:
            return

        if data.get("generated_at"):
            ts = datetime.strptime(data["generated_at"], "%Y-%m-%d %H:%M:%S").timestamp()
            g = GaugeMetricFamily(
                "qa_pipeline_report_timestamp_seconds", "최종 리포트 생성 시각 (unix epoch)"
            )
            g.add_metric([], ts)
            yield g

        overall = GaugeMetricFamily(
            "qa_pipeline_overall_success", "전체 파이프라인 성공 여부 (1=성공, 0=실패)"
        )
        overall.add_metric([], 1 if data.get("overall_success") else 0)
        yield overall

        quality = data.get("quality", {})
        if quality.get("available"):
            yield from _emit_fields(quality, QUALITY_FIELDS)

            verdict = GaugeMetricFamily(
                "qa_quality_verdict_info", "AI 품질평가 최종 판정 (라벨로 표시, 값은 항상 1)",
                labels=["verdict"],
            )
            verdict.add_metric([quality.get("verdict", "unknown")], 1)
            yield verdict

        functional = data.get("functional", {})
        if functional.get("available"):
            yield from _emit_fields(functional, TEST_FIELDS)

            all_passed = GaugeMetricFamily(
                "qa_test_all_passed", "pytest 전체 통과 여부 (1=통과, 0=실패)"
            )
            all_passed.add_metric([], 1 if functional.get("all_passed") else 0)
            yield all_passed

        performance = data.get("performance", {})
        if performance.get("available"):
            yield from _emit_fields(performance, PERFORMANCE_FIELDS)

            thresholds = GaugeMetricFamily(
                "qa_perf_thresholds_passed", "k6 임계값 충족 여부 (1=충족, 0=미달)"
            )
            thresholds.add_metric([], 1 if performance.get("thresholds_passed") else 0)
            yield thresholds


def main() -> None:
    REGISTRY.register(ReportCollector())
    start_http_server(EXPORT_PORT)
    print(f"[report_exporter] http://localhost:{EXPORT_PORT}/metrics 에서 QA 리포트 지표 제공 중")
    print(f"[report_exporter] 데이터 소스: {FINAL_REPORT_PATH}")
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    main()
