from collections import OrderedDict
import hashlib
import edge_tts
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

from app.api.deps import get_current_user
from app.core.security import decode_access_token
from app.database.models import User

router = APIRouter(prefix="/api/tts", tags=["tts"])

_TTS_CACHE: OrderedDict[str, bytes] = OrderedDict()
_MAX_CACHE = 100


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)
    voice: str = "en-IN-NeerjaNeural"


def _clean_text(text: str) -> str:
    return text.replace("*", "").replace("#", "").replace("`", "").strip()


def _cache_key(voice: str, clean: str) -> str:
    return hashlib.sha256(f"{voice}:{clean}".encode("utf-8")).hexdigest()


async def _stream_and_cache(clean: str, voice: str, key: str):
    chunks: list[bytes] = []
    communicate = edge_tts.Communicate(clean, voice)
    async for chunk in communicate.stream():
        if chunk["type"] == "audio" and chunk["data"]:
            chunks.append(chunk["data"])
            yield chunk["data"]
    if chunks:
        _TTS_CACHE[key] = b"".join(chunks)
        _TTS_CACHE.move_to_end(key)
        while len(_TTS_CACHE) > _MAX_CACHE:
            _TTS_CACHE.popitem(last=False)


@router.post("")
async def synthesize_speech(req: TTSRequest, user: User = Depends(get_current_user)):
    clean = _clean_text(req.text)
    if not clean:
        raise HTTPException(status_code=400, detail="Empty text for TTS")

    key = _cache_key(req.voice, clean)
    if key in _TTS_CACHE:
        _TTS_CACHE.move_to_end(key)
        return Response(content=_TTS_CACHE[key], media_type="audio/mpeg")

    return StreamingResponse(_stream_and_cache(clean, req.voice, key), media_type="audio/mpeg")


@router.get("")
async def synthesize_speech_get(
    text: str = Query(..., min_length=1, max_length=1500),
    voice: str = Query(default="en-IN-NeerjaNeural"),
    token: str = Query(...),
):
    decode_access_token(token)
    clean = _clean_text(text)
    if not clean:
        raise HTTPException(status_code=400, detail="Empty text for TTS")

    key = _cache_key(voice, clean)
    if key in _TTS_CACHE:
        _TTS_CACHE.move_to_end(key)
        return Response(content=_TTS_CACHE[key], media_type="audio/mpeg")

    return StreamingResponse(_stream_and_cache(clean, voice, key), media_type="audio/mpeg")
