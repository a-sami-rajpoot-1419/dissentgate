"""The live demo's service: the final model judges payments of simulated example cards.

Start with: uvicorn --factory dissentgate.api:create_app
There is no way to send a real card: a request names an example and a few allowed changes.
"""

from __future__ import annotations

import hmac
import logging
import os
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import asdict, replace
from pathlib import Path
from threading import BoundedSemaphore
from typing import Annotated, Any, Literal

import numpy as np
from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBearer
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from dissentgate import card_model, history, stories
from dissentgate.card_model import REVIEW_OVER, CardModel
from dissentgate.policy import Action, Costs
from dissentgate.stories import WAYS, Changes, StoryBook, UnknownStory, Verdict

MAX_BODY_BYTES = 64 * 1024
MIN_TOKEN = 32
AT_ONCE = 4  # judgements running side by side in one server; the rest wait briefly
PATIENCE = 2.0  # seconds to wait for a free place before saying the service is busy
MINUTES_IN_30_DAYS = 30 * history.DAY
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}
ERRORS = {
    401: ("unauthorized", "This service needs a valid access token."),
    404: ("not_found", "We couldn't find that page."),
    405: ("not_allowed", "That action isn't available here."),
    503: ("busy", "The model is busy. Try again in a few seconds."),
}
DECISIONS: dict[Action, Literal["approve", "ask", "block"]] = {
    Action.APPROVE: "approve",
    Action.REVIEW: "ask",
    Action.BLOCK: "block",
}

logger = logging.getLogger(__name__)
bearer = HTTPBearer(auto_error=False)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


Name = Annotated[str, Field(min_length=1, max_length=40, pattern=r"^[a-z0-9-]+$")]


class ChangeRequest(Strict):
    amount: Annotated[float | None, Field(ge=0.01, le=20_000, allow_inf_nan=False)] = None
    way: Literal["chip", "swipe", "online"] | None = None
    shop_type: Name | None = None
    place: Name | None = None
    minutes_after_last: Annotated[int | None, Field(ge=1, le=MINUTES_IN_30_DAYS)] = None


class JudgeRequest(Strict):
    story: Name
    step: int = Field(ge=0, le=100)
    changes: ChangeRequest = ChangeRequest()
    memory: bool = True


class Judgement(BaseModel):
    decision: Literal["approve", "ask", "block"]
    chance: float
    milliseconds: float


class WhatIf(Judgement):
    id: Literal["usual-amount", "chip-at-home", "quiet-day", "no-memory"]


class Truth(BaseModel):
    fraud: bool
    kind: str | None


class JudgeResponse(Judgement):
    memory: bool
    what_if: list[WhatIf]
    truth: Truth | None  # unknown once the payment was changed


class Step(BaseModel):
    time: str
    amount: float
    way: str
    shop_type: str
    place: str
    refused: bool


class Story(BaseModel):
    id: str
    title: str
    summary: str
    earlier_payments: int
    steps: list[Step]


class Choice(BaseModel):
    id: str
    name: str


class StoriesResponse(BaseModel):
    source: str
    stories: list[Story]
    shop_types: list[Choice]
    places: list[Choice]
    ways: list[str]


class ModelResponse(BaseModel):
    fingerprint: str
    examples: str
    block_from: float
    review_must_save: float
    costs: dict[str, float]
    simulated: bool = True


def error_response(
    status: int, code: str, message: str, request_id: str, extra: Mapping[str, str] | None = None
) -> JSONResponse:
    body = {"code": code, "message": message, "request_id": request_id}
    headers = {**SECURITY_HEADERS, "X-Request-ID": request_id, **(extra or {})}
    return JSONResponse(body, status, headers=headers)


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


def judgement(verdict: Verdict) -> dict[str, Any]:
    return {
        "decision": DECISIONS[verdict.action],
        "chance": round(verdict.chance, 5),
        "milliseconds": round(verdict.milliseconds, 1),
    }


def describe(book: StoryBook, story: dict[str, Any]) -> dict[str, Any]:
    first, start = book.step(story["id"], 0)
    pay, steps = book.pay, []
    for row, step in enumerate(story["steps"], start=start):
        when = history.START + np.timedelta64(int(pay.minute[row]), "m")
        steps.append(
            {
                **step,
                "time": str(when.astype("datetime64[m]")),
                "amount": float(pay.amount[row]),
                "way": WAYS[pay.mode[row]],
                "refused": bool(pay.decline[row] > 0),
            }
        )
    names = {name: story[name] for name in ("id", "title", "summary")}
    return {**names, "earlier_payments": start - first, "steps": steps}


def what_if(book: StoryBook, asked: JudgeRequest, changes: Changes) -> list[dict[str, Any]]:
    """The same payment with one thing different. This shows influence, not the cause of fraud."""
    usual = book.usual_amount(asked.story, asked.step)
    others: list[tuple[str, Changes, dict[str, bool]]] = [
        ("usual-amount", replace(changes, amount=usual), {}),
        ("chip-at-home", replace(changes, way="chip", place="home"), {}),
        ("quiet-day", changes, {"quiet": True}),
        ("no-memory", changes, {"memory": False}),
    ]
    return [
        {"id": name, **judgement(book.judge(asked.story, asked.step, other, **options))}
        for name, other, options in others
    ]


def create_app(book: StoryBook | None = None, token: str | None = None) -> FastAPI:
    token = token or required_setting("DISSENTGATE_API_TOKEN")
    if len(token) < MIN_TOKEN:
        raise RuntimeError(f"DISSENTGATE_API_TOKEN needs at least {MIN_TOKEN} characters.")
    if book is None:
        folder = Path(required_setting("DISSENTGATE_FILES_DIR"))
        model = CardModel.load(folder, card_model.RELEASED)
        book = StoryBook.load(folder, model, stories.RELEASED)
    cards, secret, places = book, token.encode(), BoundedSemaphore(AT_ONCE)
    listing = {
        "source": cards.about["source"],
        "stories": [describe(cards, story) for story in cards.about["stories"]],
        "shop_types": cards.about["shop_types"],
        "places": [p for p in cards.about["places"] if p["id"] != "online"],
        "ways": WAYS,
    }
    # The interactive pages load scripts from another site, so only the plain description is served.
    app = FastAPI(title="DissentGate", version="1.0.0", docs_url=None, redoc_url=None)
    app.add_middleware(RequestGuard)

    def allowed(given: Annotated[Any, Depends(bearer)]) -> None:
        if given is None or not hmac.compare_digest(given.credentials.encode(), secret):
            raise HTTPException(401, headers={"WWW-Authenticate": "Bearer"})

    @contextmanager
    def place() -> Iterator[None]:
        if not places.acquire(timeout=PATIENCE):
            raise HTTPException(503, headers={"Retry-After": "3"})
        try:
            yield
        finally:
            places.release()

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, error: RequestValidationError) -> JSONResponse:
        first = error.errors()[0]
        where = ".".join(str(part) for part in first["loc"] if part != "body")
        text = f"{where or 'Request'}: {first['msg']}."
        return error_response(422, "invalid_input", text, request.state.request_id)

    @app.exception_handler(UnknownStory)
    async def unknown(request: Request, error: UnknownStory) -> JSONResponse:
        return error_response(422, "invalid_input", str(error), request.state.request_id)

    @app.exception_handler(HTTPException)
    async def refused(request: Request, error: HTTPException) -> JSONResponse:
        other = ("request_failed", "That request couldn't be completed.")
        code, text = ERRORS.get(error.status_code, other)
        ref = request.state.request_id
        return error_response(error.status_code, code, text, ref, error.headers)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "model": card_model.RELEASED[:12]}

    v1 = APIRouter(prefix="/v1", dependencies=[Depends(allowed)])

    @v1.get("/model", response_model=ModelResponse)
    def about_model() -> Any:
        costs = Costs()
        return {
            "fingerprint": card_model.RELEASED,
            "examples": stories.RELEASED,
            "block_from": costs.block_line,
            "review_must_save": REVIEW_OVER,
            "costs": asdict(costs),
        }

    @v1.get("/stories", response_model=StoriesResponse)
    def all_stories() -> Any:
        return listing

    @v1.post("/judge", response_model=JudgeResponse)
    def judge(asked: JudgeRequest, request: Request) -> Any:
        changes = Changes(**asked.changes.model_dump())
        with place():
            verdict = cards.judge(asked.story, asked.step, changes, memory=asked.memory)
            others = what_if(cards, asked, changes) if asked.memory else []
        _, row = cards.step(asked.story, asked.step)
        fraud, kind = bool(cards.pay.fraud[row]), int(cards.pay.pattern[row])
        truth = {"fraud": fraud, "kind": history.PATTERNS.get(kind)} if not changes else None
        ref = request.state.request_id
        logger.info("judged", extra={"request_id": ref, "action": verdict.action.name})
        return {
            **judgement(verdict),
            "memory": asked.memory,
            "what_if": others,
            "truth": truth,
        }

    app.include_router(v1)
    return app
