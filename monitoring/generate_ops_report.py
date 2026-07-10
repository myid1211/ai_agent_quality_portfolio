# Prometheus/Grafana에서 운영 지표 스냅샷과 Grafana 알림 이력을 가져와
# 운영 모니터링 보고서(JSON/Markdown)를 생성합니다.
#
# 사전 조건: Prometheus, Grafana, FastAPI 앱(app/main.py)이 모두 떠 있어야 합니다.
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import requests

MONITORING_DIR = Path(__file__).resolve().parent
REPORTS_DIR = MONITORING_DIR / "reports"

PROMETHEUS_URL = os.environ.get("PROMETHEUS_URL", "http://localhost:9090")
GRAFANA_URL = os.environ.get("GRAFANA_URL", "http://localhost:3000")
GRAFANA_USER = os.environ.get("GRAFANA_USER", "admin")
GRAFANA_PASSWORD = os.environ.get("GRAFANA_PASSWORD", "admin")


def prom_query(expr: str):
    resp = requests.get(f"{PROMETHEUS_URL}/api/v1/query", params={"query": expr}, timeout=10)
    resp.raise_for_status()
    result = resp.json()["data"]["result"]
    if not result:
        return None
    return float(result[0]["value"][1])


def get_prometheus_snapshot() -> dict:
    total_requests = prom_query("sum(chat_requests_total)") or 0
    error_requests = prom_query('sum(chat_requests_total{status="error"})') or 0
    error_rate = (error_requests / total_requests) if total_requests else 0

    return {
        "total_requests": total_requests,
        "error_requests": error_requests,
        "error_rate": error_rate,
        "avg_latency_sec": prom_query(
            "rate(chat_request_duration_seconds_sum[5m]) / rate(chat_request_duration_seconds_count[5m])"
        ) or 0,
        "p95_latency_sec": prom_query(
            "histogram_quantile(0.95, sum(rate(chat_request_duration_seconds_bucket[5m])) by (le))"
        ) or 0,
        "p99_latency_sec": prom_query(
            "histogram_quantile(0.99, sum(rate(chat_request_duration_seconds_bucket[5m])) by (le))"
        ) or 0,
        "cpu_usage_percent": prom_query("process_cpu_usage_percent") or 0,
        "memory_rss_mb": (prom_query("process_memory_rss_bytes") or 0) / (1024 * 1024),
    }


def get_latency_trend(minutes: int = 15, step_sec: int = 60) -> list:
    """최근 N분간 p95 응답시간 추이를 query_range로 가져온다."""
    now = datetime.now().timestamp()
    start = now - minutes * 60
    expr = "histogram_quantile(0.95, sum(rate(chat_request_duration_seconds_bucket[1m])) by (le))"

    resp = requests.get(
        f"{PROMETHEUS_URL}/api/v1/query_range",
        params={"query": expr, "start": start, "end": now, "step": step_sec},
        timeout=10,
    )
    resp.raise_for_status()
    result = resp.json()["data"]["result"]
    if not result:
        return []

    return [
        {"time": datetime.fromtimestamp(ts).strftime("%H:%M:%S"), "p95_latency_sec": float(v)}
        for ts, v in result[0]["values"]
        if v != "NaN"
    ]


def get_grafana_alert_history() -> list:
    resp = requests.get(
        f"{GRAFANA_URL}/api/annotations",
        params={"type": "alert"},
        auth=(GRAFANA_USER, GRAFANA_PASSWORD),
        timeout=10,
    )
    resp.raise_for_status()

    return [
        {
            "alert_name": a["alertName"],
            "prev_state": a["prevState"],
            "new_state": a["newState"],
            "time": datetime.fromtimestamp(a["time"] / 1000).strftime("%Y-%m-%d %H:%M:%S"),
            "text": a["text"],
        }
        for a in resp.json()
    ]


def get_grafana_active_alerts() -> list:
    resp = requests.get(
        f"{GRAFANA_URL}/api/prometheus/grafana/api/v1/rules",
        auth=(GRAFANA_USER, GRAFANA_PASSWORD),
        timeout=10,
    )
    resp.raise_for_status()
    groups = resp.json()["data"]["groups"]

    return [
        {"name": rule["name"], "state": rule["state"], "last_evaluation": rule.get("lastEvaluation")}
        for group in groups
        for rule in group["rules"]
    ]


def write_json(data: dict) -> None:
    path = REPORTS_DIR / "ops_report.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def write_markdown(data: dict) -> None:
    s = data["prometheus_snapshot"]
    lines = [
        "# 운영 모니터링 보고서",
        "",
        f"- 생성 시각: {data['generated_at']}",
        "",
        "## Prometheus 지표",
        f"- 총 요청 수: {s['total_requests']:.0f}",
        f"- 에러율: {s['error_rate']:.2%}",
        f"- 평균 응답시간: {s['avg_latency_sec'] * 1000:.0f}ms",
        f"- p95 응답시간: {s['p95_latency_sec'] * 1000:.0f}ms",
        f"- p99 응답시간: {s['p99_latency_sec'] * 1000:.0f}ms",
        f"- CPU 사용률: {s['cpu_usage_percent']:.1f}%",
        f"- 메모리(RSS): {s['memory_rss_mb']:.1f}MB",
        "",
        "## 응답시간 추이 (최근)",
        "",
        "| 시각 | p95 응답시간(초) |",
        "|---|---|",
    ]
    for point in data["latency_trend"]:
        lines.append(f"| {point['time']} | {point['p95_latency_sec']:.3f} |")

    lines.append("")
    lines.append("## Grafana 현재 알림 상태")
    lines.append("")
    if data["active_alerts"]:
        lines.append("| 알림명 | 상태 | 마지막 평가 |")
        lines.append("|---|---|---|")
        for a in data["active_alerts"]:
            lines.append(f"| {a['name']} | {a['state']} | {a['last_evaluation']} |")
    else:
        lines.append("설정된 알림 규칙이 없습니다.")

    lines.append("")
    lines.append("## Grafana 알림 이력")
    lines.append("")
    if data["alert_history"]:
        lines.append("| 시각 | 알림명 | 상태 변화 | 상세 |")
        lines.append("|---|---|---|---|")
        for h in data["alert_history"]:
            lines.append(f"| {h['time']} | {h['alert_name']} | {h['prev_state']} → {h['new_state']} | {h['text']} |")
    else:
        lines.append("알림 이력이 없습니다.")

    path = REPORTS_DIR / "ops_report.md"
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main() -> int:
    REPORTS_DIR.mkdir(exist_ok=True)

    try:
        prometheus_snapshot = get_prometheus_snapshot()
        latency_trend = get_latency_trend()
    except requests.exceptions.RequestException as e:
        print(f"[ERROR] Prometheus 호출 실패: {e}", file=sys.stderr)
        return 1

    try:
        alert_history = get_grafana_alert_history()
        active_alerts = get_grafana_active_alerts()
    except requests.exceptions.RequestException as e:
        print(f"[ERROR] Grafana 호출 실패: {e}", file=sys.stderr)
        return 1

    data = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "prometheus_snapshot": prometheus_snapshot,
        "latency_trend": latency_trend,
        "active_alerts": active_alerts,
        "alert_history": alert_history,
    }

    write_json(data)
    write_markdown(data)

    print("[REPORT] 운영 모니터링 리포트 생성 완료")
    print(f"  - {REPORTS_DIR / 'ops_report.json'}")
    print(f"  - {REPORTS_DIR / 'ops_report.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
