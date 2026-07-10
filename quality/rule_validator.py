"""
rule_validator.py
AI 평가 전에 기본적인 규칙 검증(핵심 키워드 포함 여부 등)을 수행합니다.
AI 평가 결과가 이상하더라도 최소한의 오류를 먼저 걸러내기 위한 1차 방어선입니다.
"""


def validate(test_case: dict, ai_answer: str) -> dict:
    """
    expected_keyword가 ai_answer에 포함되어 있는지 검사합니다.

    Returns:
        {
            "keyword_found": bool,
            "rule_status": "PASS" | "FAIL",
            "rule_reason": str,
        }
    """
    expected_keyword = test_case.get("expected_keyword", "")
    keyword_found = (expected_keyword in ai_answer) if expected_keyword else True

    if keyword_found:
        rule_status = "PASS"
        rule_reason = f"예상 핵심 키워드 '{expected_keyword}'가 답변에 포함되어 있습니다."
    else:
        rule_status = "FAIL"
        rule_reason = f"예상 핵심 키워드 '{expected_keyword}'가 답변에 포함되어 있지 않습니다."

    return {
        "keyword_found": keyword_found,
        "rule_status": rule_status,
        "rule_reason": rule_reason,
    }
