"""Settings. API keys are NOT here: the router reads them from the environment (.env) itself."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", extra="ignore")

    DATA_DIR: Path = REPO_ROOT / "data"
    CACHE_DIR: Path = REPO_ROOT / "cache"
    DATABASE_URL: str = "postgresql+psycopg://rulesapp:rulesapp@localhost:5433/rulesapp"
    TEST_DATABASE_URL: str = "postgresql+psycopg://rulesapp:rulesapp@localhost:5433/rulesapp_test"
    QDRANT_URL: str = "http://localhost:6333"
    RULESAPP_LLM: Literal["real", "fake"] = "real"
    JOBS_WORKER_ENABLED: bool = True
    JOBS_WORKERS: int = 2        # worker threads (FOR UPDATE SKIP LOCKED keeps jobs unique)
    CONTENT_PREWARM: bool = True  # after a game becomes ready, queue overview+quiz (base docs) for uk and en
    CONTENT_PREWARM_MAX: int = 4  # at most this many pre-generations per game
    WARMUP_MODELS: bool = True   # load bge-m3 + reranker in a background thread at startup
    CORS_ORIGINS: list[str] = ["http://localhost:5173"]
    SESSION_COOKIE: str = "rm_session"   # accounts (DECISIONS 35): httpOnly cookie with the session token
    SESSION_DAYS: int = 30
    SESSION_COOKIE_SECURE: bool = False  # True behind HTTPS
    # web fallback (unofficial answers from the web when the rulebook refuses); OFF by default
    TWO_STAGE_ANSWER: bool = False   # stage 2: rewrite the verified answer in plain language (qa/simplify.py); code-checked
    QUERY_PLANNER: bool = True       # one LLM call plans the search (qa/planner.py); False = rewrite + embedding routing
    HRAG_VARIANT: str = "V3"         # understanding layer in answers (qa/hrag.py): off | V1 | V2 | V3; V3 needs the artefacts of the game, else V0
    ANSWER_CRITIC: bool = False      # one critic call (content model) reviews/revises each draft answer (qa/critic.py); experiments/answer_critic.yaml
    HRAG_ALL_LANGS: bool = True      # use the uk understanding layers (game model, chunk contexts) for questions in any language
    CHAT_REASONING: str | None = None  # reasoning_effort of the chat answer call only (low|medium|high); None = none (experiments/chat_thinking.yaml)
    TERM_NOTES: bool = True          # answers: translated terms without originals in the text + (i) term notes (qa/term_notes.py); experiments/term_notes.yaml
    OCR_ENABLED: bool = True         # game preparation: a PDF without a text layer is recognised with Tesseract (ingest/ocr.py)
    OCR_LANGS: str = "ukr+eng"       # Tesseract languages, only the installed ones are used
    OCR_TESSDATA: str = ""           # Tesseract tessdata folder; "" = TESSDATA_PREFIX or a standard install location
    VOICE_ASR_ENABLED: bool = True   # questions by voice: Whisper on the local GPU (voice/asr.py); experiments/voice.yaml
    VOICE_ASR_MODEL: str = "openai/whisper-large-v3-turbo"
    VOICE_ASR_HINT: bool = True      # pass the game title + terms to Whisper as its prompt (voice/hints.py)
    VOICE_MAX_SECONDS: float = 60.0  # longest accepted recording
    VOICE_SAVE_RECORDINGS: bool = False  # evaluation only: keep each recording + transcript in cache/voice/eval (local, outside git)
    VOICE_TTS_ENABLED: bool = True   # read-aloud of answers with Piper (voice/tts.py)
    VOICE_TTS_UK_ENGINE: Literal["holos", "piper"] = "holos"  # Ukrainian read-aloud: HolosTTS (if installed) or Piper
    VOICE_HOLOS_MODEL: str = "patriotyk/HolosTTS"
    VOICE_HOLOS_VOICE: str = "Speaker_36"   # one of HolosTTS preset voices (cache/voice/compare/index.html)
    VOICE_TTS_EN_ENGINE: Literal["kokoro", "piper"] = "kokoro"  # English read-aloud: Kokoro-82M (if installed) or Piper
    VOICE_KOKORO_MODEL: str = "hexgrad/Kokoro-82M"
    VOICE_KOKORO_VOICE: str = "af_heart"    # first letter = accent (a American, b British)
    VOICE_TTS_DIR: Path = REPO_ROOT / "cache" / "voice" / "piper"
    VOICE_TTS_UK: str = "uk_UA-ukrainian_tts-medium"
    VOICE_TTS_EN: str = "en_US-lessac-medium"
    VOICE_TTS_SPEAKER: int = 1       # speaker of a multi-speaker voice
    FIGDESC_INGEST: bool = True      # game preparation: describe figure regions with the vision model, store as figdesc chunks (figdesc/pipeline.py)
    FIGDESC_MAX_IN_CONTEXT: int = 3  # at most this many figdesc chunks in one answer context (B2 rule, qa/retrieval.py); 0 = never
    UNDERSTANDING_AUTO: bool = True  # after a game is ready, queue the understanding job (contexts + game model; understanding/service.py)
    BGG_AUTO_MATCH: bool = True      # after a game is ready, match it with BoardGameGeek (cover, reference facts; bgg/service.py); needs BGG_API_TOKEN
    WEB_FALLBACK_ENABLED: bool = False
    WEB_FALLBACK_MODE: Literal["button", "auto"] = "button"
    WEB_FALLBACK_MONTHLY_CREDITS: int = 200     # HARD cap of Tavily credits per calendar month (UTC); never exceeded
    WEB_FALLBACK_DAILY_PER_CLIENT: int = 15     # web answers per client (hash of IP + user-agent) per day
    WEB_FALLBACK_CACHE_DAYS: int = 7
    WEB_FALLBACK_MAX_CREDITS_PER_REQUEST: int = 5
    TAVILY_API_KEY: str = ""                    # from .env, backend only, never logged
    BGG_API_TOKEN: str = ""
    STACKEXCHANGE_KEY: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
