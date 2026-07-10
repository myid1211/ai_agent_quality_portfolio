import http from "k6/http";
import { check, sleep } from "k6";

const BASE_URL = __ENV.BASE_URL || "http://localhost:8000";

const testCases = JSON.parse(open("../quality/test_cases.json"));
const QUESTIONS = testCases.map((tc) => tc.user_question);

export const options = {
  summaryTrendStats: ["avg", "min", "med", "p(90)", "p(95)", "p(99)", "max"],
  scenarios: {
    ramping_chat_load: {
      executor: "ramping-vus",
      startVUs: 0,
      stages: [
        { duration: "10s", target: 2 },
        { duration: "20s", target: 2 },
        { duration: "10s", target: 0 },
      ],
    },
  },
  thresholds: {
    http_req_failed: ["rate<0.05"],
    http_req_duration: ["p(95)<8000"],
  },
};

export default function () {
  const question = QUESTIONS[Math.floor(Math.random() * QUESTIONS.length)];
  const payload = JSON.stringify({ question });
  const params = { headers: { "Content-Type": "application/json" } };

  const res = http.post(`${BASE_URL}/chat`, payload, params);

  check(res, {
    "status is 200": (r) => r.status === 200,
    "has rule_based_chatbot_answer": (r) => {
      try {
        return typeof r.json("rule_based_chatbot_answer") === "string";
      } catch {
        return false;
      }
    },
  });

  sleep(1);
}

export function handleSummary(data) {
  const m = data.metrics;
  const pct = (v) => `${(v * 100).toFixed(2)}%`;
  const ms = (v) => `${v.toFixed(0)}ms`;

  const lines = [
    "# k6 부하 테스트 결과 요약",
    "",
    `- 총 요청 수: ${m.http_reqs.values.count}`,
    `- 초당 요청 수(RPS): ${m.http_reqs.values.rate.toFixed(2)}`,
    `- 최대 VU: ${m.vus_max.values.max}`,
    `- 실패율: ${pct(m.http_req_failed.values.rate)}`,
    `- 체크 통과율: ${pct(m.checks.values.rate)}`,
    "",
    "## 응답시간 (http_req_duration)",
    `- avg: ${ms(m.http_req_duration.values.avg)}`,
    `- p50 (med): ${ms(m.http_req_duration.values.med)}`,
    `- p95: ${ms(m.http_req_duration.values["p(95)"])}`,
    `- p99: ${ms(m.http_req_duration.values["p(99)"])}`,
    `- max: ${ms(m.http_req_duration.values.max)}`,
    "",
    "## 임계값(Thresholds) 결과",
    ...Object.entries(m).filter(([, v]) => v.thresholds).flatMap(([name, v]) =>
      Object.entries(v.thresholds).map(
        ([expr, res]) => `- ${name} ${expr}: ${res.ok ? "PASS" : "FAIL"}`
      )
    ),
    "",
  ].join("\n");

  return {
    stdout: lines,
    "results/summary.md": lines,
    "results/summary.json": JSON.stringify(data, null, 2),
  };
}
