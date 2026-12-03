"""Voice endpoints: status, recognition of a recorded question (WAV), read-aloud of a stored answer (WAV)."""
from __future__ import annotations

import hashlib
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from .. import models as m
from .. import schemas_api as S
from ..config import get_settings
from ..db import get_session
from ..deps import game_access
from . import asr, hints, tts

router = APIRouter(prefix="/api", tags=["voice"])
log = logging.getLogger("rulesapp.voice")
MAX_BYTES = 8 * 1024 * 1024


def get_asr():
    """Override in tests (an object with transcribe(audio, lang, hint) and count_tokens(text)); None = unavailable."""
    return asr.get_engine() if asr_available() else None


def get_tts():
    return tts.get_engine()


def asr_available() -> bool:
    s = get_settings()
    if not s.VOICE_ASR_ENABLED:
        return False
    try:
        import transformers  # noqa: F401
        from huggingface_hub import try_to_load_from_cache
        return isinstance(try_to_load_from_cache(s.VOICE_ASR_MODEL, "config.json"), str)
    except Exception:  # noqa: BLE001
        return False


_warm_started = False


def _warm(engine, speaker) -> None:
    """Load the voice models in the background the first time a page asks for the status, so the first click does
    not wait for loading (Whisper ~5 s, HolosTTS + stress model ~8 s)."""
    global _warm_started
    if _warm_started:
        return
    _warm_started = True
    import threading

    def run():
        for fn in (getattr(engine, "warm", None), getattr(speaker, "warm", None)):
            try:
                if fn:
                    fn()
            except Exception:  # noqa: BLE001
                log.exception("voice warm-up failed")
    threading.Thread(target=run, name="voice-warmup", daemon=True).start()


def _auto_transcribe(engine, audio, hint_for, langs=("uk", "en")) -> tuple[str, str, str | None]:
    """(lang, text, hint) for a recording of unknown language. Short phrases ("раз, два, три") often give the language
    token no clear winner, and decoding in the wrong language yields nonsense in it; then both app languages are
    decoded and the reading without foreign letters and with the higher mean token log-probability wins."""
    p = engine.language_probs(audio, langs)
    first = max(p, key=p.get)
    hint = hint_for(first)
    text, score = engine.transcribe_scored(audio, first, hint)
    if p[first] >= asr.SURE_LANG and not asr.foreign_letters(text, first):
        return first, text, hint
    best = (asr.foreign_letters(text, first), -score, first, text, hint)
    for other in langs:
        if other == first:
            continue
        h = hint_for(other)
        t, sc = engine.transcribe_scored(audio, other, h)
        best = min(best, (asr.foreign_letters(t, other), -sc, other, t, h))
    log.info("ASR auto: p=%s first=%s %r -> %s %r", {k: round(v, 3) for k, v in p.items()}, first, text[:60],
             best[2], best[3][:60])
    return best[2], best[3], best[4]


@router.get("/voice/status", response_model=S.VoiceStatus)
def status(engine=Depends(get_asr), speaker=Depends(get_tts)):
    out = S.VoiceStatus(asr=engine is not None, tts=[x for x in ("uk", "en") if speaker.available(x)])
    _warm(engine, speaker)
    return out


@router.post("/games/{game_id}/transcribe", dependencies=[Depends(game_access)], response_model=S.TranscribeResponse)
async def transcribe(game_id: int, request: Request, lang: str = Query("auto", pattern="^(uk|en|auto)$"),
                     db: Session = Depends(get_session), engine=Depends(get_asr)):
    if engine is None:
        raise HTTPException(404, "voice input is not available")
    game = db.get(m.Game, game_id)
    if game is None:
        raise HTTPException(404, "game not found")
    data = await request.body()
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "recording is too large")
    s = get_settings()
    try:
        audio = asr.decode_wav(data, s.VOICE_MAX_SECONDS)
    except asr.AudioError as e:
        raise HTTPException(422, str(e))
    from starlette.concurrency import run_in_threadpool
    def hint_for(code: str) -> str | None:
        if not s.VOICE_ASR_HINT:
            return None
        return hints.build_hint(game.title, hints.game_terms(db, game, code), code, engine.count_tokens)

    if lang == "auto" and not asr.is_silent(audio) and hasattr(engine, "language_probs"):
        # the language that was spoken decides, as for typed questions (not the UI language)
        lang, text, hint = await run_in_threadpool(_auto_transcribe, engine, audio, hint_for)
    else:
        if lang == "auto":
            lang = "uk" if asr.is_silent(audio) else await run_in_threadpool(engine.detect_language, audio)
        hint = hint_for(lang)
        text = await run_in_threadpool(engine.transcribe, audio, lang, hint)
    if s.VOICE_SAVE_RECORDINGS:
        _save_recording(s.CACHE_DIR / "voice" / "eval", data, {"game_id": game_id, "slug": game.slug, "lang": lang,
                                                                "text": text, "hint": hint})
    return S.TranscribeResponse(text=text, seconds=round(len(audio) / asr.SR, 2), hinted=bool(hint), lang=lang)


def _save_recording(folder, data: bytes, meta: dict) -> None:
    import json
    from datetime import datetime, timezone
    try:
        folder.mkdir(parents=True, exist_ok=True)
        stem = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
        (folder / f"{stem}.wav").write_bytes(data)
        (folder / f"{stem}.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    except OSError:
        log.warning("could not keep the recording in %s", folder)


@router.get("/messages/{message_id}/speech", responses={200: {"content": {"audio/wav": {}}}},
            response_class=Response)
def speech(message_id: int, db: Session = Depends(get_session), speaker=Depends(get_tts)):
    msg = db.get(m.Message, message_id)
    if msg is None or msg.role != m.MessageRole.assistant:
        raise HTTPException(404, "message not found")
    lang = msg.lang if msg.lang in ("uk", "en") else "uk"
    if not speaker.available(lang):
        raise HTTPException(404, "read-aloud is not available for this language")
    from ..qa import terms as qterms
    glossary = qterms.load_memory(db, msg.conversation.game_id, lang) if lang != "en" else {}
    text = tts.speakable(msg.text, lang, glossary)
    if not text:
        raise HTTPException(422, "nothing to read")
    s = get_settings()
    engine = speaker.engine_name(lang) if hasattr(speaker, "engine_name") else "custom"
    key = hashlib.sha1(f"{lang}|{engine}|{text}".encode()).hexdigest()[:16]
    path = s.CACHE_DIR / "voice" / "tts" / f"{message_id}-{key}.wav"
    if path.exists():
        wav = path.read_bytes()
    else:
        wav = speaker.synth(text, lang)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(wav)
        except OSError:
            log.warning("tts cache write failed for %s", path)
    return Response(wav, media_type="audio/wav", headers={"Cache-Control": "private, max-age=86400"})
