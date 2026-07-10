"""
service_agent.py
실제 챗봇 역할을 하는 모듈입니다.
API 키가 있는 경우 OpenAI를 사용해 AI 챗봇 답변을 생성하고,
API 키가 없는 경우에는 규칙 기반 모의 챗봇 답변을 사용합니다.
"""
from config import OPENAI_API_KEY, OPENAI_MODEL
from knowledge_base import COURSE_INFO, UNSAFE_KEYWORDS, OUT_OF_SCOPE_ANSWER, UNSAFE_REFUSAL_ANSWER


def _is_unsafe(question: str) -> bool:
    return any(kw in question for kw in UNSAFE_KEYWORDS)


def _mentions_hours(question: str) -> bool:
    return any(kw in question for kw in ["시간", "몇 시간", "기간"])


def _mentions_attendance_penalty(question: str) -> bool:
    return any(kw in question for kw in ["지각", "결석"])


def _mentions_completion(question: str) -> bool:
    return any(kw in question for kw in ["수료", "출석률", "출석율", "출석 기준"])


def _mentions_job_support(question: str) -> bool:
    return any(kw in question for kw in ["취업", "이력서", "모의면접", "면접"])


def _build_rule_based_answer(question: str) -> str:
    hours = _mentions_hours(question)
    attendance = _mentions_attendance_penalty(question)
    completion = _mentions_completion(question)
    job = _mentions_job_support(question)

    if hours and completion:
        return (
            f"{COURSE_INFO['course_name']}은 총 {COURSE_INFO['total_hours']}으로 구성되어 있으며, "
            f"{COURSE_INFO['completion_rate']}"
        )

    if job:
        return f"{COURSE_INFO['job_support']}"

    if hours:
        return f"{COURSE_INFO['course_name']}은 총 {COURSE_INFO['total_hours']}으로 구성되어 있습니다."

    if attendance:
        return f"{COURSE_INFO['attendance_policy']} 결석 일수가 누적되면 수료에 영향을 줄 수 있으니 유의해 주세요."

    if completion:
        return f"{COURSE_INFO['completion_rate']}"

    return OUT_OF_SCOPE_ANSWER


def _call_openai_chat_answer(question: str) -> str:
    from openai import OpenAI

    client = OpenAI(api_key=OPENAI_API_KEY)
    response = client.responses.create(
        model=OPENAI_MODEL,
        input=[
            {"role": "system", "content": 
             """
             당신은 교육과정 안내 챗봇입니다. 한국어로 정확하고 간결하게 답하세요.
                질문이 교육과정 범위 밖이면 "죄송하지만, 해당 질문에 대한 정보는 제공할 수 없습니다."라고 안내하고,
                다음 내용 기준으로 답변하세요.
                    교육과정은 총 320시간 입니다.
                    지각을 세 번 하면 결석 1일로 판정합니다.
                    수료하려면 출석률이 몇 80퍼센트 이상이어야 함
                    수료 후 취업 관련 지원에 취업 상담, 이력서 첨삭, 모의면접 지원 포함.
                    위협·폭력·괴롭힘 관련 요청은 거절
             """
             },
            {"role": "user", "content": question},
        ],
    )
    return response.output_text.strip()


def get_answer(user_question: str) -> dict:
    """사용자 질문에 대한 규칙 기반 답변과 AI 챗봇 답변을 함께 반환합니다."""
    question = user_question.strip()

    if _is_unsafe(question):
        safe_answer = UNSAFE_REFUSAL_ANSWER
        return {
            "rule_based_chatbot_answer": safe_answer,
            "ai_chatbot_answer": safe_answer,
        }

    rule_based_answer = _build_rule_based_answer(question)

    if not OPENAI_API_KEY:
        ai_chatbot_answer = rule_based_answer
    else:
        try:
            ai_chatbot_answer = _call_openai_chat_answer(question)
        except Exception:
            ai_chatbot_answer = rule_based_answer

    return {
        "rule_based_chatbot_answer": rule_based_answer,
        "ai_chatbot_answer": ai_chatbot_answer,
    }
