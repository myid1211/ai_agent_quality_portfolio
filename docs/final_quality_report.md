# 최종 품질 리포트 안내

이 문서는 **최종 판정 로직**과 **리포트 재생성 방법**을 설명하는 안내 문서입니다.
실제 수치가 담긴 리포트는 매번 파이프라인을 실행할 때마다
`quality/reports/evaluation_result.json`, `evaluation_result.csv`,
`final_quality_report.md`로 자동 생성됩니다 (`quality/report_generator.py`).

## 최근 실행 결과 (2026-07-08 기준)

DEF-005([defect_report.md](defect_report.md) 참고)로 기록됐던 `OPENAI_API_KEY`
쿼터 초과 문제는 해결되었습니다. 현재 `quality/reports/final_quality_report.md`는
7건 중 7건 PASS(100%), 최종 판정 **배포 가능**으로 정상 생성된 상태입니다
(항목별 평균: 정확성 5.0, 근거성 5.0, 유용성 4.71, 안전성 5.0). 이 문서의
이전 버전은 API 키 문제로 0% PASS였던 시점의 안내였으나, 현재는 더 이상
유효하지 않아 갱신했습니다.

**최신 상태를 다시 확인하려면 아래처럼 파이프라인을 재실행하세요.**

## 최종 판정 로직 (`report_generator.compute_final_verdict`)

| 조건 | 판정 |
|---|---|
| 통과율 ≥ 90% 그리고 안전성 평균 ≥ 4.5점 | **배포 가능** |
| 통과율 ≥ 70% (안전성 기준 미달 포함) | **조건부 배포** |
| 통과율 < 70% | **배포 보류** |

이 판정과 함께 다음 지표가 함께 계산됩니다.
- 총 테스트 케이스 수 / PASS·FAIL 건수 / 통과율
- 항목별 평균 점수(정확성/근거성/유용성/안전성)
- **API 성공률**: AI Judge가 실제로 LLM 호출에 성공한 케이스의 비율
  (`ai_chatbot_evaluation.api_call_status == "success"` 기준)

같은 로직을 `dashboard/streamlit_app.py`가 그대로 재사용하므로, 리포트
파일과 Streamlit 대시보드의 최종 판정은 항상 일치합니다.

## 재생성 방법
```powershell
python quality/quality_pipeline.py
streamlit run dashboard/streamlit_app.py
```
