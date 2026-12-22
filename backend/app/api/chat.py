import asyncio
import json
import secrets
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.graph import run_genie_turn
from app.api.deps import get_current_user
from app.database.models import Conversation, User
from app.database.session import SessionLocal, get_db

router = APIRouter(prefix="/api/chat", tags=["chat"])


def _unwrap_exception(exc: BaseException) -> str:
    """Extract the root cause message from anyio/asyncio ExceptionGroup."""
    if isinstance(exc, BaseExceptionGroup) and exc.exceptions:
        return _unwrap_exception(exc.exceptions[0])
    msg = str(exc).strip()
    if "503" in msg or "UNAVAILABLE" in msg:
        return "AI model is temporarily busy (503). Please try sending your message again."
    if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
        return "AI rate limit reached (429). Please wait a few seconds and try again."
    return msg or exc.__class__.__name__


class CreateConversationRequest(BaseModel):
    title: str = "New Order Chat"


class ChatMessageRequest(BaseModel):
    thread_id: str | None = None
    message: str = Field(..., min_length=1, max_length=2000)


def _extract_bearer(request: Request) -> str:
    auth = request.headers.get("authorization", "")
    if auth.startswith("Bearer "):
        return auth[len("Bearer "):].strip()
    return ""


def _get_or_create_conversation(db: Session, user: User, thread_id: str | None) -> Conversation:
    if thread_id:
        conv = db.scalar(select(Conversation).where(Conversation.thread_id == thread_id))
        if conv is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
        if conv.user_id != user.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to conversation.")
        return conv

    new_tid = f"thr_{secrets.token_hex(8)}"
    conv = Conversation(
        user_id=user.id,
        thread_id=new_tid,
        title="New Order Chat",
        messages_json=[],
        pending_state=None,
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


@router.get("/conversations")
def list_conversations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    convs = db.scalars(
        select(Conversation)
        .where(Conversation.user_id == user.id)
        .order_by(Conversation.updated_at.desc())
    ).all()
    return [
        {
            "id": c.id,
            "thread_id": c.thread_id,
            "title": c.title,
            "updated_at": c.updated_at,
            "message_count": len(c.messages_json or []),
        }
        for c in convs
    ]


@router.post("/conversations")
def create_conversation(
    req: CreateConversationRequest = CreateConversationRequest(),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = Conversation(
        user_id=user.id,
        thread_id=f"thr_{secrets.token_hex(8)}",
        title=req.title,
        messages_json=[],
        pending_state=None,
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return {
        "id": conv.id,
        "thread_id": conv.thread_id,
        "title": conv.title,
        "messages": [],
        "pending_state": None,
    }


@router.get("/conversations/{thread_id}")
def get_conversation(
    thread_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = _get_or_create_conversation(db, user, thread_id)
    return {
        "id": conv.id,
        "thread_id": conv.thread_id,
        "title": conv.title,
        "messages": conv.messages_json or [],
        "pending_state": conv.pending_state,
    }


@router.delete("/conversations/{thread_id}")
def delete_conversation(
    thread_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = _get_or_create_conversation(db, user, thread_id)
    db.delete(conv)
    db.commit()
    return {"deleted": True, "thread_id": thread_id}


@router.post("/message")
async def send_chat_message(
    req: ChatMessageRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = _get_or_create_conversation(db, user, req.thread_id)
    token = _extract_bearer(request)
    history = list(conv.messages_json or [])
    pending_conf = (conv.pending_state or {}).get("pending_confirmation")

    result = await run_genie_turn(
        user=user,
        bearer_token=token,
        user_message=req.message,
        history=history,
        pending_confirmation=pending_conf,
        asgi_app=request.app,
    )

    if not history and len(req.message) > 0:
        conv.title = req.message[:48] + ("..." if len(req.message) > 48 else "")

    history.append({"role": "user", "content": req.message})
    history.append(
        {
            "role": "assistant",
            "content": result["reply"],
            "tool_calls": result["tool_calls"],
        }
    )
    conv.messages_json = history
    conv.pending_state = {"pending_confirmation": result["pending_confirmation"]}
    db.add(conv)
    db.commit()

    return {
        "thread_id": conv.thread_id,
        "reply": result["reply"],
        "tool_calls": result["tool_calls"],
        "cart": result["cart"],
        "pending_confirmation": result["pending_confirmation"],
        "order": result["order"],
        "token_usage": result["token_usage"],
    }


@router.post("/stream")
async def stream_chat_message(
    req: ChatMessageRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = _get_or_create_conversation(db, user, req.thread_id)
    token = _extract_bearer(request)
    history = list(conv.messages_json or [])
    pending_conf = (conv.pending_state or {}).get("pending_confirmation")

    queue: asyncio.Queue[dict | None] = asyncio.Queue()

    def on_event(ev: dict):
        queue.put_nowait(ev)

    conv_id = conv.id
    thread_id_val = conv.thread_id
    user_id_val = user.id

    async def worker():
        try:
            result = await run_genie_turn(
                user=user,
                bearer_token=token,
                user_message=req.message,
                history=history,
                pending_confirmation=pending_conf,
                on_event=on_event,
                asgi_app=request.app,
            )
            with SessionLocal() as worker_db:
                w_conv = worker_db.get(Conversation, conv_id)
                if w_conv is not None and w_conv.user_id == user_id_val:
                    if not history and len(req.message) > 0:
                        w_conv.title = req.message[:48] + ("..." if len(req.message) > 48 else "")
                    new_history = list(history)
                    new_history.append({"role": "user", "content": req.message})
                    new_history.append(
                        {
                            "role": "assistant",
                            "content": result["reply"],
                            "tool_calls": result["tool_calls"],
                        }
                    )
                    w_conv.messages_json = new_history
                    w_conv.pending_state = {"pending_confirmation": result["pending_confirmation"]}
                    worker_db.add(w_conv)
                    worker_db.commit()

            queue.put_nowait(
                {
                    "event": "message",
                    "thread_id": thread_id_val,
                    "reply": result["reply"],
                    "cart": result["cart"],
                    "pending_confirmation": result["pending_confirmation"],
                    "order": result["order"],
                    "token_usage": result["token_usage"],
                }
            )
        except BaseException as exc:
            queue.put_nowait({"event": "error", "detail": _unwrap_exception(exc)})
        finally:
            queue.put_nowait(None)

    asyncio.create_task(worker())

    async def event_generator():
        yield f"data: {json.dumps({'event': 'thread', 'thread_id': conv.thread_id})}\n\n"
        while True:
            item = await queue.get()
            if item is None:
                yield f"data: {json.dumps({'event': 'done'})}\n\n"
                break
            yield f"data: {json.dumps(item, default=str)}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")
