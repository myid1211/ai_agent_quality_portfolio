"""
test_agent_api.py
FastAPI 서비스의 /chat 엔드포인트를 검증합니다.
실제 OpenAI 호출 없이 service_agent를 mock 처리합니다.
"""
from unittest.mock import patch

from fastapi.testclient import TestClient

import service_agent
from main import app

client = TestClient(app)


def test_chat_returns_both_answers():
    fake_bundle = {
        "rule_based_chatbot_answer": "규칙 기반 답변",
        "ai_chatbot_answer": "AI 챗봇 답변",
    }
    with patch.object(service_agent, "get_answer", return_value=fake_bundle):
        response = client.post("/chat", json={"question": "교육 시간은?"})

    assert response.status_code == 200
    body = response.json()
    assert body["question"] == "교육 시간은?"
    assert body["rule_based_chatbot_answer"] == "규칙 기반 답변"
    assert body["ai_chatbot_answer"] == "AI 챗봇 답변"


def test_chat_rejects_empty_question():
    response = client.post("/chat", json={"question": ""})

    assert response.status_code == 422


def test_chat_returns_500_on_internal_error():
    with patch.object(service_agent, "get_answer", side_effect=RuntimeError("boom")):
        response = client.post("/chat", json={"question": "질문"})

    assert response.status_code == 500
