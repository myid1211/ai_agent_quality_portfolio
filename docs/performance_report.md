# 성능 테스트 리포트

## 현재 상태: 실제 LLM 경로 소규모 측정 완료 (2026-07-08)

`performance/k6_test.js`로 k6 부하 테스트를 실행했습니다. 이전 버전 리포트는
규칙 기반 경로(API 키를 비운 상태)만 측정한 결과였는데, 이번에 `OPENAI_API_KEY`
쿼터 문제(DEF-005)가 해결되어 **실제 OpenAI 호출이 포함된 LLM 경로**로 다시
측정했습니다. 아래 수치가 현재 유효한 유일한 측정 결과이며,
[performance/results/summary.md](../performance/results/summary.md),
[performance/results/summary.json](../performance/results/summary.json)와
정확히 일치합니다.

## 테스트 조건

- 대상: `POST /chat` (`quality/test_cases.json`의 질문을 무작위로 사용)
- 경로: **실제 LLM 경로** (`OPENAI_API_KEY` 설정 상태로 `service_agent.get_answer()`가
  매 요청마다 실제 OpenAI API를 호출)
- 시나리오: ramping-vus, 0 → 2 → 0 VU (총 40초) — **API 비용을 통제하기 위해
  의도적으로 소규모**로 실행 (이전 규칙기반 테스트의 20 VU와는 규모가 다름)
- 임계값: `http_req_failed rate<0.05`, `http_req_duration p(95)<8000ms`
  (LLM 네트워크 호출 지연을 감안해 규칙기반 테스트보다 높게 설정)

## 결과

```
총 요청 수: 29
초당 요청 수(RPS): 0.69
최대 VU: 2
실패율: 0.00%
체크 통과율: 100.00%

http_req_duration
  avg: 1186ms
  p50 (med): 1398ms
  p95: 1867ms
  p99: 2916ms
  max: 3304ms

Thresholds
  http_req_failed rate<0.05: PASS
  http_req_duration p(95)<8000: PASS
```

## 해석

1. 실제 LLM 경로는 규칙 기반 경로(p95 6ms)와 비교해 응답시간이 약 300배
   느립니다(p95 1867ms) — 대부분 OpenAI API 네트워크 호출 지연입니다.
2. 소규모(2 VU)에서는 실패율 0%, 임계값 전부 통과 — 낮은 동시 사용자 수에서는
   문제없이 응답합니다.
3. 이 결과는 **2 VU, 40초, 29건**이라는 작은 표본입니다. 더 높은 동시
   사용자수에서 LLM 경로가 어떻게 반응하는지(rate limit, 타임아웃 등)는
   확인되지 않았습니다.

## 향후 계획

- **더 높은 동시 사용자수**로 LLM 경로 재측정 — 단, OpenAI API 비용과 rate
  limit을 고려해 점진적으로(예: 5 VU, 10 VU) 늘려야 합니다.
- **규칙 기반 vs LLM 경로 동시 비교**: 두 경로를 나란히 그래프로 비교해
  "AI 챗봇 사용에 따른 실제 비용/지연 트레이드오프"를 문서화.
- Prometheus/Grafana를 함께 띄운 상태로 재실행하여, k6 결과와
  `chat_request_duration_seconds`(Grafana p95 패널)가 서로 일치하는지 교차
  검증 (운영 모니터링 보고서 작업과 함께 진행 예정).
