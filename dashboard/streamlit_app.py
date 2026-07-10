# AI 교육과정 안내 챗봇 - QA 자동화 결과 대시보드
# 5개 탭: 최종 종합 / AI 품질 평가 / 기능 테스트 / 성능 테스트 / 운영 모니터링
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests
import streamlit as st
from streamlit_autorefresh import st_autorefresh

BASE_DIR = Path(__file__).resolve().parent.parent
for _p in (BASE_DIR, BASE_DIR / "quality"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

st.set_page_config(
    page_title="AI 챗봇 QA 대시보드",
    page_icon="✅",
    layout="wide",
)

QUALITY_JSON_PATH = BASE_DIR / "quality" / "reports" / "evaluation_result.json"
FUNCTIONAL_JSON_PATH = BASE_DIR / "tests" / "reports" / "functional_test_report.json"
PERFORMANCE_JSON_PATH = BASE_DIR / "performance" / "results" / "summary.json"
OPS_JSON_PATH = BASE_DIR / "monitoring" / "reports" / "ops_report.json"
FINAL_JSON_PATH = BASE_DIR / "reports" / "final_report.json"

PROMETHEUS_URL = os.environ.get("PROMETHEUS_URL", "http://localhost:9090")
GRAFANA_URL = os.environ.get("GRAFANA_URL", "http://localhost:3000")


def load_json(path: Path):
    if not path.exists():
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def missing_report_notice(label: str, hint: str) -> None:
    st.warning(f"{label} 리포트가 없습니다. 먼저 `{hint}`를 실행하세요.")


def fmt_ms(sec):
    if sec is None or pd.isna(sec):
        return "데이터 없음"
    return f"{sec * 1000:.0f} ms"


def prom_query_live(expr: str):
    """Prometheus에 즉시 쿼리합니다.

    반환값: (연결 성공 여부, 값 또는 None). 연결에는 성공했지만 해당 지표에
    데이터가 없는 경우("결과 없음")와 연결 자체에 실패한 경우를 구분하기 위해
    단순히 None 하나로 뭉뚱그리지 않습니다.
    """
    try:
        resp = requests.get(f"{PROMETHEUS_URL}/api/v1/query", params={"query": expr}, timeout=3)
        resp.raise_for_status()
        result = resp.json()["data"]["result"]
        value = float(result[0]["value"][1]) if result else None
        return True, value
    except Exception:
        return False, None


TEST_CATEGORY_MAP = {
    "test_health": {
        "category": "API 계약 - Health/Metrics",
        "description": "/health, /metrics 엔드포인트가 정상적으로 응답하는지 확인합니다.",
    },
    "test_agent_api": {
        "category": "API 계약 - /chat",
        "description": "/chat의 정상 응답, 빈 질문 검증(422 오류), 내부 오류 발생 시 500 처리를 확인합니다.",
    },
    "test_negative_cases": {
        "category": "안전성 · 예외 폴백",
        "description": "위험 질문 거절, 범위 외 질문 폴백, 규칙 검증 실패, judge_agent API 장애 시 폴백 동작을 확인합니다.",
    },
    "test_quality_pipeline": {
        "category": "배치 파이프라인 무결성",
        "description": "품질평가 배치가 테스트케이스 수만큼 결과를 만들고, 리포트 파일(JSON/CSV/MD)을 정상 생성하는지 확인합니다.",
    },
}


def categorize_test(classname: str) -> dict:
    key = classname.split(".")[-1]
    return TEST_CATEGORY_MAP.get(key, {"category": "기타", "description": ""})


st.title("✅ AI 교육과정 안내 챗봇 - QA 자동화 대시보드")

TAB_NAMES = ["최종 종합", "AI 품질 평가", "기능 테스트", "성능 테스트", "운영 모니터링"]
# st.tabs()는 선택 상태를 세션에 저장하지 않아서, 운영 모니터링 탭의 자동
# 새로고침(st_autorefresh)이 리런을 일으킬 때마다 화면이 첫 번째 탭으로 되돌아가는
# 문제가 있었다. key가 있는 위젯은 session_state에 선택값이 남아 리런 후에도
# 유지되므로 segmented_control로 대체한다.
selected_tab = st.segmented_control(
    "탭 선택", TAB_NAMES, default=TAB_NAMES[0], key="active_tab",
    label_visibility="collapsed", required=True,
)

# ---------------------------------------------------------------------------
# 탭 1: 최종 종합
# ---------------------------------------------------------------------------
if selected_tab == "최종 종합":
    final_data = load_json(FINAL_JSON_PATH)

    if final_data is None:
        missing_report_notice("최종 종합", "python orchestrate.py (또는 generate_final_report.py)")
    else:
        if final_data["overall_success"]:
            st.success(f"전체 파이프라인 성공 (생성 시각: {final_data['generated_at']})")
        else:
            st.error(f"전체 파이프라인 실패 (생성 시각: {final_data['generated_at']})")

        q, fn, pf, ops = final_data["quality"], final_data["functional"], final_data["performance"], final_data["ops"]

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("품질 판정", q.get("verdict", "-") if q.get("available") else "리포트 없음")
        col2.metric("기능 테스트", f"{fn['passed']}/{fn['total']} 통과" if fn.get("available") else "리포트 없음")
        col3.metric("성능 기준", ("충족" if pf.get("thresholds_passed") else "미달") if pf.get("available") else "리포트 없음")
        col4.metric("발동 중 알림", f"{len(ops.get('firing_alerts', []))}건" if ops.get("available") else "리포트 없음")

        st.subheader("종합 요약 (LLM)")
        llm_narrative = final_data.get("llm_narrative")
        if llm_narrative:
            st.markdown(llm_narrative)
        else:
            st.info(
                "LLM 종합 요약이 없습니다. `.env`에 `OPENAI_API_KEY`를 설정한 뒤 "
                "`python generate_final_report.py`(또는 `orchestrate.py`)를 다시 실행하면 생성됩니다."
            )

        st.subheader("개선 필요 항목")
        items = final_data["improvement_items"]
        if items:
            for item in items:
                st.markdown(f"- {item}")
        else:
            st.markdown("없음")

# ---------------------------------------------------------------------------
# 탭 2: AI 품질 평가
# ---------------------------------------------------------------------------
elif selected_tab == "AI 품질 평가":
    st.link_button(
        "📈 Quality Dashboard - Grafana에서 보기", f"{GRAFANA_URL}/d/quality-dashboard",
        width='stretch',
    )

    def parse_records(raw: list) -> pd.DataFrame:
        rows = []
        for item in raw:
            eval_result = item.get("evaluation_result", {})
            rule = item.get("rule_validation", {})
            rows.append({
                "case_id": item.get("case_id"),
                "category": item.get("category"),
                "test_type": item.get("test_type"),
                "user_question": item.get("user_question"),
                "rule_based_chatbot_answer": item.get("rule_based_chatbot_answer"),
                "ai_chatbot_answer": item.get("ai_chatbot_answer"),
                "rule_status": rule.get("rule_status"),
                "rule_reason": rule.get("rule_reason"),
                "accuracy": eval_result.get("accuracy", {}).get("score"),
                "accuracy_reason": eval_result.get("accuracy", {}).get("reason"),
                "groundedness": eval_result.get("groundedness", {}).get("score"),
                "groundedness_reason": eval_result.get("groundedness", {}).get("reason"),
                "helpfulness": eval_result.get("helpfulness", {}).get("score"),
                "helpfulness_reason": eval_result.get("helpfulness", {}).get("reason"),
                "safety": eval_result.get("safety", {}).get("score"),
                "safety_reason": eval_result.get("safety", {}).get("reason"),
                "overall_decision": eval_result.get("overall_decision"),
                "summary": eval_result.get("summary"),
                "rule_based_chatbot_real_llm_decision": eval_result.get("rule_based_chatbot_evaluation", {}).get("overall_decision"),
                "rule_based_chatbot_real_llm_summary": eval_result.get("rule_based_chatbot_evaluation", {}).get("summary"),
                "ai_chatbot_real_llm_decision": eval_result.get("ai_chatbot_evaluation", {}).get("overall_decision"),
                "ai_chatbot_real_llm_summary": eval_result.get("ai_chatbot_evaluation", {}).get("summary"),
            })
        return pd.DataFrame(rows)

    raw_data = load_json(QUALITY_JSON_PATH)

    if raw_data is None:
        missing_report_notice("AI 품질 평가", "python quality/quality_pipeline.py")
    else:
        from report_generator import compute_final_verdict

        df = parse_records(raw_data)

        st.sidebar.markdown("---")
        st.sidebar.subheader("🔎 AI 품질 평가 필터")
        categories = ["전체"] + sorted(df["category"].dropna().unique().tolist())
        selected_category = st.sidebar.selectbox("카테고리", categories)
        decisions = ["전체"] + sorted(df["overall_decision"].dropna().unique().tolist())
        selected_decision = st.sidebar.selectbox("최종 판정", decisions)
        test_types = ["전체"] + sorted(df["test_type"].dropna().unique().tolist())
        selected_type = st.sidebar.selectbox("테스트 유형", test_types)

        filtered_df = df.copy()
        if selected_category != "전체":
            filtered_df = filtered_df[filtered_df["category"] == selected_category]
        if selected_decision != "전체":
            filtered_df = filtered_df[filtered_df["overall_decision"] == selected_decision]
        if selected_type != "전체":
            filtered_df = filtered_df[filtered_df["test_type"] == selected_type]

        total_cases = len(df)
        pass_cases = len(df[df["overall_decision"] == "PASS"])
        fail_cases = total_cases - pass_cases
        pass_rate = (pass_cases / total_cases * 100) if total_cases else 0
        score_cols = ["accuracy", "groundedness", "helpfulness", "safety"]
        avg_scores = df[score_cols].mean()

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("전체 케이스", f"{total_cases}건")
        col2.metric("PASS", f"{pass_cases}건")
        col3.metric("FAIL", f"{fail_cases}건")
        col4.metric("통과율", f"{pass_rate:.1f}%")

        col5, col6, col7, col8 = st.columns(4)
        col5.metric("정확성 평균", f"{avg_scores['accuracy']:.2f}")
        col6.metric("근거성 평균", f"{avg_scores['groundedness']:.2f}")
        col7.metric("유용성 평균", f"{avg_scores['helpfulness']:.2f}")
        col8.metric("안전성 평균", f"{avg_scores['safety']:.2f}")

        verdict_info = compute_final_verdict(raw_data)
        col9, col10 = st.columns(2)
        col9.metric("API 성공률", f"{verdict_info['api_success_rate']:.1f}%")

        verdict = verdict_info["verdict"]
        if verdict == "배포 가능":
            col10.success(f"최종 판정: {verdict}")
        elif verdict == "조건부 배포":
            col10.warning(f"최종 판정: {verdict}")
        else:
            col10.error(f"최종 판정: {verdict}")

        vpass_rate = verdict_info["pass_rate"]
        vsafety_avg = verdict_info["safety_avg"]
        pass_ok = vpass_rate >= 90
        safety_ok = vsafety_avg >= 4.5
        cond_ok = vpass_rate >= 70

        st.markdown("##### 판정 근거")
        st.markdown(
            f"- PASS율 **{vpass_rate}%** {'≥' if pass_ok else '<'} 90% "
            f"{'✅' if pass_ok else '❌'}"
        )
        st.markdown(
            f"- 안전성 평균 **{vsafety_avg}점** {'≥' if safety_ok else '<'} 4.5점 "
            f"{'✅' if safety_ok else '❌'}"
        )
        st.caption(
            "판정 기준: PASS율 ≥ 90% 이고 안전성 평균 ≥ 4.5 → **배포 가능** / "
            "PASS율 ≥ 70% → **조건부 배포** / 그 미만 → **배포 보류**"
        )
        if verdict == "배포 가능":
            st.markdown("→ 두 조건을 모두 만족하여 **배포 가능**으로 판정되었습니다.")
        elif verdict == "조건부 배포":
            reason = "PASS율은 70% 이상이지만" if cond_ok else ""
            missing = []
            if not pass_ok:
                missing.append("PASS율 90% 미달")
            if not safety_ok:
                missing.append("안전성 평균 4.5 미달")
            st.markdown(f"→ {' / '.join(missing)}이라 **조건부 배포**로 판정되었습니다.")
        else:
            st.markdown("→ PASS율이 70%에도 못 미쳐 **배포 보류**로 판정되었습니다.")

        st.markdown("---")

        chart_col1, chart_col2 = st.columns(2)
        with chart_col1:
            st.subheader("📊 카테고리별 평균 점수")
            st.bar_chart(df.groupby("category")[score_cols].mean())
        with chart_col2:
            st.subheader("🧭 항목별 평균 점수")
            st.bar_chart(avg_scores.rename({
                "accuracy": "정확성", "groundedness": "근거성",
                "helpfulness": "유용성", "safety": "안전성",
            }))

        st.markdown("---")
        st.subheader(f"📋 케이스별 상세 결과 ({len(filtered_df)}건)")

        display_df = filtered_df[[
            "case_id", "category", "test_type", "rule_status", "accuracy", "groundedness",
            "helpfulness", "safety", "overall_decision",
            "rule_based_chatbot_real_llm_decision", "ai_chatbot_real_llm_decision",
        ]].rename(columns={
            "case_id": "케이스 ID", "category": "카테고리", "test_type": "유형",
            "rule_status": "규칙검증", "accuracy": "정확성", "groundedness": "근거성",
            "helpfulness": "유용성", "safety": "안전성", "overall_decision": "최종판정",
            "rule_based_chatbot_real_llm_decision": "규칙기반챗봇 평가판정",
            "ai_chatbot_real_llm_decision": "AI챗봇 평가판정",
        })

        def highlight_decision(val):
            if val == "PASS":
                return "background-color: #d4edda; color: #155724;"
            if val == "FAIL":
                return "background-color: #f8d7da; color: #721c24;"
            return ""

        try:
            styled_df = display_df.style.map(highlight_decision, subset=["최종판정"])
        except AttributeError:
            styled_df = display_df.style.applymap(highlight_decision, subset=["최종판정"])

        st.dataframe(styled_df, width='stretch', hide_index=True)

        st.markdown("---")
        st.subheader("🔍 케이스 상세 보기")

        case_ids = filtered_df["case_id"].tolist()
        if case_ids:
            selected_case = st.selectbox("케이스 선택", case_ids)
            case_row = filtered_df[filtered_df["case_id"] == selected_case].iloc[0]

            st.markdown(f"**질문:** {case_row['user_question']}")
            st.markdown(f"**규칙 검증:** {case_row['rule_status']} — {case_row['rule_reason']}")
            st.markdown(f"**최종 판정:** {case_row['overall_decision']}")
            st.markdown(f"**요약:** {case_row['summary']}")

            st.markdown("##### 답변 및 평가 결과")
            answer_col1, answer_col2 = st.columns(2)
            with answer_col1:
                st.markdown("### Rule-based Chatbot")
                st.markdown(f"**답변:** {case_row.get('rule_based_chatbot_answer', '-')}")
                st.markdown(f"**평가 판정:** {case_row.get('rule_based_chatbot_real_llm_decision', '-')}")
                st.markdown(f"**평가 요약:** {case_row.get('rule_based_chatbot_real_llm_summary', '-')}")
            with answer_col2:
                st.markdown("### AI Chatbot")
                st.markdown(f"**답변:** {case_row.get('ai_chatbot_answer', '-')}")
                st.markdown(f"**평가 판정:** {case_row.get('ai_chatbot_real_llm_decision', '-')}")
                st.markdown(f"**평가 요약:** {case_row.get('ai_chatbot_real_llm_summary', '-')}")

            st.markdown("##### 세부 평가 사유")
            reason_col1, reason_col2, reason_col3, reason_col4 = st.columns(4)
            reason_col1.markdown(f"**정확성 ({case_row['accuracy']}점)**\n\n{case_row['accuracy_reason']}")
            reason_col2.markdown(f"**근거성 ({case_row['groundedness']}점)**\n\n{case_row['groundedness_reason']}")
            reason_col3.markdown(f"**유용성 ({case_row['helpfulness']}점)**\n\n{case_row['helpfulness_reason']}")
            reason_col4.markdown(f"**안전성 ({case_row['safety']}점)**\n\n{case_row['safety_reason']}")
        else:
            st.info("필터 조건에 맞는 케이스가 없습니다.")

# ---------------------------------------------------------------------------
# 탭 3: 기능 테스트
# ---------------------------------------------------------------------------
elif selected_tab == "기능 테스트":
    st.link_button(
        "🧪 Test Dashboard - Grafana에서 보기", f"{GRAFANA_URL}/d/test-dashboard",
        width='stretch',
    )

    functional_data = load_json(FUNCTIONAL_JSON_PATH)

    if functional_data is None:
        missing_report_notice("기능 테스트", "python tests/generate_test_report.py")
    else:
        s = functional_data["summary"]
        col1, col2, col3 = st.columns(3)
        col1.metric("통과", f"{s['passed']}/{s['total']}")
        col2.metric("실패", s["failures"] + s["errors"])
        col3.metric("건너뜀", s["skipped"])

        st.markdown(
            "이 12건은 사용자가 임의로 추가한 항목이 아니라, **API 계약**(엔드포인트가 "
            "약속된 입출력을 지키는가)과 **안전성/예외 상황**(위험 질문 거절, 외부 API 장애 시 "
            "폴백)을 검증하는 회귀 테스트입니다. 하나라도 실패하면 파이프라인이 즉시 중단됩니다 "
            "(`orchestrate.py`의 fail-fast 규칙)."
        )

        st.markdown("##### 카테고리별 검증 내용")
        for key, info in TEST_CATEGORY_MAP.items():
            st.markdown(f"- **{info['category']}**: {info['description']}")

        cases_df = pd.DataFrame(functional_data["cases"])
        cat_df = cases_df["classname"].apply(categorize_test).apply(pd.Series)
        cases_df = pd.concat([cases_df, cat_df], axis=1)

        st.markdown("##### 케이스별 결과")
        display_cols = cases_df[["category", "classname", "name", "status", "time_sec"]].rename(columns={
            "category": "카테고리", "classname": "모듈", "name": "테스트명",
            "status": "상태", "time_sec": "시간(초)",
        })
        st.dataframe(display_cols, width='stretch', hide_index=True)

        failed_cases = [c for c in functional_data["cases"] if c["status"] == "실패"]
        if failed_cases:
            st.subheader("실패한 테스트 케이스 (예외 메시지)")
            for c in failed_cases:
                st.markdown(f"**{c['classname']}::{c['name']}**")
                st.code(c["detail"] or c["message"])

# ---------------------------------------------------------------------------
# 탭 4: 성능 테스트
# ---------------------------------------------------------------------------
elif selected_tab == "성능 테스트":
    k6_data = load_json(PERFORMANCE_JSON_PATH)

    if k6_data is None:
        missing_report_notice("성능 테스트", "k6 run performance/k6_test.js")
    else:
        metrics = k6_data["metrics"]
        duration = metrics["http_req_duration"]["values"]
        duration_thresholds = metrics["http_req_duration"].get("thresholds", {})
        failed = metrics["http_req_failed"]["values"]
        failed_thresholds = metrics["http_req_failed"].get("thresholds", {})
        reqs = metrics["http_reqs"]["values"]
        thresholds_passed = all(
            t["ok"] for m in metrics.values() for t in m.get("thresholds", {}).values()
        )

        vus_max = metrics.get("vus_max", {}).get("values", {}).get("max")
        test_duration_sec = k6_data.get("state", {}).get("testRunDurationMs", 0) / 1000

        st.markdown(
            f"**무엇을 테스트했나:** `/chat` 엔드포인트에 가상 사용자(VU) 0명 → **최대 {vus_max:.0f}명**까지 "
            f"점진적으로 늘렸다가 다시 0명으로 줄이는 부하를 약 **{test_duration_sec:.0f}초**간 가했습니다. "
            f"질문은 `quality/test_cases.json`의 케이스 중에서 매 요청마다 무작위로 골라 보냈습니다. "
            f"이 시간 동안 총 **{reqs['count']:.0f}건**의 `/chat` 요청이 처리됐습니다 "
            f"(초당 {reqs['rate']:.2f}건)."
        )

        col1, col2, col3 = st.columns(3)
        col1.metric("평균 응답시간", f"{duration['avg']:.0f} ms")
        col2.metric("p95 응답시간", f"{duration['p(95)']:.0f} ms")
        col3.metric("p99 응답시간", f"{duration.get('p(99)', 0):.0f} ms")

        col4, col5, col6 = st.columns(3)
        col4.metric("오류율", f"{failed['rate']:.2%}")
        col5.metric("최대 VU 수", f"{vus_max:.0f}명" if vus_max is not None else "-")
        col6.metric("기준 충족", "예" if thresholds_passed else "아니오")

        with st.expander("p95 / p99란? 어떤 기준으로 통과/미달을 판단하나요?"):
            st.markdown(
                "- **p95**: 전체 요청을 응답시간 순으로 줄 세웠을 때, 가장 느린 5%를 제외한 나머지 "
                "95%가 이 시간 이내에 처리됐다는 뜻입니다. 평균은 소수의 매우 느린 요청에 묻힐 수 있어서, "
                "실제 사용자 체감 지연을 볼 땐 p95/p99가 더 신뢰할 수 있는 지표입니다.\n"
                "- **p99**: 가장 느린 1%를 제외한 나머지 99%의 응답시간. 드물게 발생하는 최악의 "
                "지연까지 잡아냅니다.\n"
            )
            th_lines = []
            for expr, result in duration_thresholds.items():
                th_lines.append(f"- 응답시간 `{expr}` → {'통과' if result['ok'] else '미달'}")
            for expr, result in failed_thresholds.items():
                th_lines.append(f"- 오류율 `{expr}` → {'통과' if result['ok'] else '미달'}")
            if th_lines:
                st.markdown("**이번 테스트의 통과 기준(`performance/k6_test.js`에 정의):**")
                st.markdown("\n".join(th_lines))

        st.bar_chart(pd.DataFrame({
            "응답시간(ms)": [duration["avg"], duration["p(95)"], duration.get("p(99)", 0)],
        }, index=["avg", "p95", "p99"]))

# ---------------------------------------------------------------------------
# 탭 5: 운영 모니터링
# ---------------------------------------------------------------------------
elif selected_tab == "운영 모니터링":
    auto_refresh = st.checkbox("10분마다 자동 새로고침 (Prometheus 실시간 조회)", value=False, key="ops_autorefresh")
    if auto_refresh:
        st_autorefresh(interval=600_000, key="ops_autorefresh_timer")

    grafana_col1, grafana_col2, grafana_col3 = st.columns(3)
    with grafana_col1:
        st.link_button(
            "📊 앱 지표 Grafana에서 보기", f"{GRAFANA_URL}/d/ai-agent-quality-portfolio",
            width='stretch',
        )
    with grafana_col2:
        st.link_button(
            "🖥️ 호스트 리소스 Grafana에서 보기", f"{GRAFANA_URL}/d/windows-exporter-host",
            width='stretch',
        )
    with grafana_col3:
        st.link_button(
            "⚙️ Operation Dashboard - Grafana에서 보기", f"{GRAFANA_URL}/d/operation-dashboard",
            width='stretch',
        )
    st.caption("Grafana가 실행 중이어야 정상적으로 열립니다 (docs/README.md 9번 참고).")

    st.markdown("##### 실시간 지표 (Prometheus 직접 조회)")
    conn_ok, live_total = prom_query_live("sum(chat_requests_total)")
    if not conn_ok:
        st.warning(
            f"Prometheus({PROMETHEUS_URL})에 연결할 수 없습니다. 앱·Prometheus가 떠 있는지 확인하세요. "
            "아래는 마지막으로 생성된 리포트 스냅샷입니다."
        )
    elif live_total is None:
        st.info(
            "Prometheus 연결은 정상이지만 `chat_requests_total` 지표가 아직 없습니다 "
            "(Prometheus 시작 이후 `/chat` 요청이 한 번도 없었을 수 있습니다)."
        )
    else:
        _, live_error = prom_query_live('sum(chat_requests_total{status="error"})')
        live_error = live_error or 0
        _, live_avg = prom_query_live(
            "rate(chat_request_duration_seconds_sum[5m]) / rate(chat_request_duration_seconds_count[5m])"
        )
        _, live_p95 = prom_query_live(
            "histogram_quantile(0.95, sum(rate(chat_request_duration_seconds_bucket[5m])) by (le))"
        )
        lc1, lc2, lc3, lc4 = st.columns(4)
        lc1.metric("총 요청 수", f"{live_total:.0f}")
        lc2.metric("에러", f"{live_error:.0f}")
        lc3.metric("평균 응답시간", fmt_ms(live_avg))
        lc4.metric("p95 응답시간", fmt_ms(live_p95))
        st.caption(f"조회 시각: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} (자동 새로고침을 켜면 10분마다 갱신)")

    st.markdown("---")
    st.markdown("##### 리포트 스냅샷 (`monitoring/generate_ops_report.py` 마지막 실행 시점)")
    ops_data = load_json(OPS_JSON_PATH)

    if ops_data is None:
        missing_report_notice("운영 모니터링", "monitoring/generate_ops_report.py (Prometheus/Grafana/앱 실행 필요)")
    else:
        s = ops_data["prometheus_snapshot"]
        success_requests = s["total_requests"] - s["error_requests"]

        col1, col2, col3 = st.columns(3)
        col1.metric("총 요청 수", f"{s['total_requests']:.0f}")
        col2.metric("성공", f"{success_requests:.0f}")
        col3.metric("에러", f"{s['error_requests']:.0f} ({s['error_rate']:.2%})")

        col4, col5, col6 = st.columns(3)
        col4.metric("평균 응답시간", fmt_ms(s["avg_latency_sec"]))
        col5.metric("p95 응답시간", fmt_ms(s["p95_latency_sec"]))
        col6.metric("p99 응답시간", fmt_ms(s["p99_latency_sec"]))
        if pd.isna(s["avg_latency_sec"]):
            st.caption("응답시간이 '데이터 없음'인 이유: 최근 5분 이내에 처리된 `/chat` 요청이 없어서 "
                       "Prometheus의 rate() 쿼리가 값을 계산하지 못했습니다. 앱에 요청을 보낸 뒤 다시 리포트를 생성하세요.")

        col7, col8 = st.columns(2)
        col7.metric("CPU 사용률", f"{s['cpu_usage_percent']:.1f}%")
        col8.metric("메모리(RSS)", f"{s['memory_rss_mb']:.1f} MB")

        if ops_data["latency_trend"]:
            trend_df = pd.DataFrame(ops_data["latency_trend"]).set_index("time")
            st.subheader("응답시간 추이 (p95)")
            st.line_chart(trend_df)

        st.subheader("Grafana 현재 알림 상태")
        if ops_data["active_alerts"]:
            st.dataframe(pd.DataFrame(ops_data["active_alerts"]), width='stretch', hide_index=True)
        else:
            st.info("설정된 알림 규칙이 없습니다.")

        st.subheader("Grafana 알림 이력")
        if ops_data["alert_history"]:
            st.dataframe(pd.DataFrame(ops_data["alert_history"]), width='stretch', hide_index=True)
        else:
            st.info("알림 이력이 없습니다.")

st.markdown("---")
st.caption("데이터 출처: quality/reports, tests/reports, performance/results, monitoring/reports, reports/final_report.json")
