"""
metrics.py
Prometheus 계측 지표를 정의합니다.
- chat_requests_total: /chat 요청 수 (성공/실패)
- chat_request_duration_seconds: /chat 응답 시간
- process_cpu_usage_percent, process_memory_rss_bytes: 프로세스 CPU/메모리 사용량
"""
import time
from contextlib import contextmanager

import psutil
from prometheus_client import (
    CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest,
)

CHAT_REQUEST_COUNT = Counter(
    "chat_requests_total", "Total /chat requests", ["status"]
)
CHAT_REQUEST_LATENCY = Histogram(
    "chat_request_duration_seconds", "Latency of /chat requests in seconds"
)

PROCESS_CPU_USAGE = Gauge(
    "process_cpu_usage_percent", "Current process CPU usage percent"
)
PROCESS_MEMORY_RSS = Gauge(
    "process_memory_rss_bytes", "Current process resident memory in bytes"
)

_process = psutil.Process()
_process.cpu_percent()  # 첫 호출은 항상 0.0을 반환하므로 기준점만 잡아둔다


@contextmanager
def track_chat_request():
    start = time.perf_counter()
    try:
        yield
        CHAT_REQUEST_COUNT.labels(status="success").inc()
    except Exception:
        CHAT_REQUEST_COUNT.labels(status="error").inc()
        raise
    finally:
        CHAT_REQUEST_LATENCY.observe(time.perf_counter() - start)


def latest_metrics() -> tuple[bytes, str]:
    PROCESS_CPU_USAGE.set(_process.cpu_percent())
    PROCESS_MEMORY_RSS.set(_process.memory_info().rss)
    return generate_latest(), CONTENT_TYPE_LATEST
