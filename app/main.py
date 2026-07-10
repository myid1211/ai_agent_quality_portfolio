"""
main.py
FastAPI 기반 AI Agent 서비스 엔트리포인트입니다.

엔드포인트:
- GET  /health   : 헬스체크
- POST /chat     : 사용자 질문에 대한 규칙 기반/AI 챗봇 답변 반환
- GET  /metrics  : Prometheus 지표 노출

배치로 테스트케이스를 돌려 리포트를 생성하는 파이프라인은
quality/quality_pipeline.py로 분리되어 있습니다.
"""
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
ROOT_DIR = APP_DIR.parent
for _p in (ROOT_DIR, APP_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from fastapi import FastAPI, HTTPException
from fastapi.responses import Response

import service_agent
from logger_config import get_logger
from metrics import latest_metrics, track_chat_request
from schemas import ChatRequest, ChatResponse, HealthResponse

logger = get_logger(__name__)

app = FastAPI(title="AI Agent Quality Portfolio", version="1.0.0")


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    logger.info("chat request received: %s", request.question)
    try:
        with track_chat_request():
            answer_bundle = service_agent.get_answer(request.question)
    except Exception as e:
        logger.exception("chat request failed")
        raise HTTPException(status_code=500, detail=str(e))

    return ChatResponse(
        question=request.question,
        rule_based_chatbot_answer=answer_bundle["rule_based_chatbot_answer"],
        ai_chatbot_answer=answer_bundle["ai_chatbot_answer"],
    )


@app.get("/metrics")
def metrics() -> Response:
    body, content_type = latest_metrics()
    return Response(content=body, media_type=content_type)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
