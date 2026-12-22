"""Scoring service. Start with: uvicorn --factory dissentgate.api:create_app"""

from __future__ import annotations

import logging
import os
import uuid
from pathlib import Path
from typing import Annotated, Any, Literal

import numpy as np
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from dissentgate.models import MODEL_NAMES, ModelBundle
from dissentgate.policy import Action

MAX_BODY_BYTES = 64 * 1024
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}
MESSAGES = {404: "We couldn't find that page.", 405: "That action isn't available here."}

logger = logging.getLogger(__name__)

Feature = Annotated[float, Field(ge=-1e9, le=1e9, allow_inf_nan=False)]


class ScoreRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    features: list[Feature | None] = Field(min_length=1, max_length=1000)


class ScoreResponse(BaseModel):
    decision: Literal["approve", "block", "review"]
    reason: str
    scores: dict[str, float | None]
    model_version: str
    synthetic_model: bool = True


def error_response(status: int, code: str, message: str, request_id: str) -> JSONResponse:
    body = {"code": code, "message": message, "request_id": request_id}
    return JSONResponse(body, status, headers={**SECURITY_HEADERS, "X-Request-ID": request_id})


class RequestGuard:
    """Give each request an ID, limit its size and hide internal errors."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = uuid.uuid4().hex[:12]
        scope.setdefault("state", {})["request_id"] = request_id

        # Count real bytes: the Content-Length header can be missing or wrong.
        body, more = b"", True
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body += message.get("body", b"")
            more = message.get("more_body", False)
            if len(body) > MAX_BODY_BYTES:
                text = "That request is too large. The limit is 64 KB."
                await error_response(413, "too_large", text, request_id)(scope, receive, send)
                return

        delivered = started = False

        async def replay() -> Message:
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": body, "more_body": False}

        async def send_with_headers(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                extra = {**SECURITY_HEADERS, "X-Request-ID": request_id}
                present = {name.lower() for name, _ in message["headers"]}
                message["headers"] = [
                    *message["headers"],
                    *(
                        (name.lower().encode(), value.encode())
                        for name, value in extra.items()
                        if name.lower().encode() not in present
                    ),
                ]
            await send(message)

        try:
            await self.app(scope, replay, send_with_headers)
        except Exception:
            logger.exception("unhandled error", extra={"request_id": request_id})
            if started:
                raise
            text = f"Something went wrong on our side. Reference: {request_id}"
            await error_response(500, "internal_error", text, request_id)(scope, receive, send)


def required_setting(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} is not set. See .env.example.")
    return value


def create_app(bundle: ModelBundle | None = None, version: str | None = None) -> FastAPI:
    if bundle is None or version is None:
        version = required_setting("DISSENTGATE_BUNDLE_HASH")
        bundle = ModelBundle.load(Path(required_setting("DISSENTGATE_BUNDLE_DIR")), version)
    models, model_version = bundle, version[:12]
    app = FastAPI(title="DissentGate", version="0.0.1")
    app.add_middleware(RequestGuard)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, error: RequestValidationError) -> JSONResponse:
        first = error.errors()[0]
        place = ".".join(str(part) for part in first["loc"] if part != "body")
        text = f"{place or 'Request'}: {first['msg']}."
        return error_response(422, "invalid_input", text, request.state.request_id)

    @app.exception_handler(HTTPException)
    async def refused(request: Request, error: HTTPException) -> JSONResponse:
        text = MESSAGES.get(error.status_code, "That request couldn't be completed.")
        code = {404: "not_found", 405: "not_allowed"}.get(error.status_code, "request_failed")
        return error_response(error.status_code, code, text, request.state.request_id)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "model_version": model_version}

    @app.post("/v1/score", response_model=ScoreResponse)
    def score(payload: ScoreRequest, request: Request) -> Any:
        expected = models.feature_count
        if len(payload.features) != expected:
            text = f"features: expected {expected} values, received {len(payload.features)}."
            return error_response(422, "invalid_input", text, request.state.request_id)
        row = np.array([[np.nan if v is None else v for v in payload.features]], dtype=np.float64)
        scores = models.scores(row)
        action = Action(int(models.policy.decide(scores)[0]))
        if not np.isfinite(scores).all():
            reason = "A model didn't respond, so this case was sent for review."
        elif action is Action.REVIEW:
            reason = "The models disagree, so a person should decide."
        else:
            reason = "The models agree closely enough to act automatically."
        logger.info("scored", extra={"request_id": request.state.request_id, "action": action.name})
        return ScoreResponse(
            decision=action.name.lower(),  # type: ignore[arg-type]
            reason=reason,
            scores={
                name: round(float(value), 4) if np.isfinite(value) else None
                for name, value in zip(MODEL_NAMES, scores[0], strict=True)
            },
            model_version=model_version,
        )

    return app
