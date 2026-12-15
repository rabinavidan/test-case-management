"""Public "Ask about my experience" endpoints (see api/profile_chat.py)."""
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from .. import profile_chat
from ..rate_limit import limiter

router = APIRouter()


class ProfileQuestion(BaseModel):
    question: str = Field(min_length=1, max_length=profile_chat.MAX_QUESTION_CHARS)

    @field_validator("question")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        # Rejected by the model, not the handler, so the 422 has FastAPI's
        # standard validation-error shape that the OpenAPI schema promises.
        if not value.strip():
            raise ValueError("Question is empty")
        return value.strip()


class ProfileAnswer(BaseModel):
    answer: str
    sources: list[str]
    prompt_version: str


@router.get("/api/profile-chat/status")
def profile_chat_status():
    return {"enabled": profile_chat.is_enabled()}


@router.post("/api/profile-chat", response_model=ProfileAnswer)
@limiter.limit("10/minute")
def ask_profile(request: Request, body: ProfileQuestion):
    question = body.question
    if not profile_chat.is_enabled():
        # Feature flag off (or no model key): the endpoint behaves as absent.
        raise HTTPException(status_code=404, detail="The chatbot is not enabled")
    try:
        text, sections = profile_chat.answer(question)
    except profile_chat.ProfileChatError:
        raise HTTPException(status_code=502, detail="The assistant is unavailable right now. Please try again later.")
    return ProfileAnswer(answer=text, sources=[s.title for s in sections],
                         prompt_version=profile_chat.PROFILE_CHAT_PROMPT_VERSION)
