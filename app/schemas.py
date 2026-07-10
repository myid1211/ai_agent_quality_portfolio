"""
schemas.py
FastAPI 요청/응답 검증을 위한 Pydantic 모델입니다.
"""
from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, description="사용자 질문")


class ChatResponse(BaseModel):
    question: str
    rule_based_chatbot_answer: str
    ai_chatbot_answer: str


class HealthResponse(BaseModel):
    status: str
