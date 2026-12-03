"""Read-aloud of answers. Ukrainian: HolosTTS (patriotyk, MIT, GPU; chosen by a listening + intelligibility comparison,
cache/voice/compare), English: Kokoro-82M; Piper as the fallback for both. The text is first made speakable: citation markers,
markdown marks and parenthesised original terms in another script are dropped, Latin-script game terms with a known
translation of this game are replaced by it, line breaks become pauses; HolosTTS also gets numbers as words."""
from __future__ import annotations

import io
import re
import threading
import wave
from pathlib import Path

from ..config import get_settings

MAX_CHARS = 3000
_MARKER = re.compile(r"\s*\[\d{1,3}(?:\s*,\s*\d{1,3})*\]")
_SUP = re.compile(r"[¹²³⁰⁴-⁹]+")
_MD = re.compile(r"\*\*|__|`|^#{1,6}\s*", re.M)
_BULLET = re.compile(r"^\s*(?:[-*•–]\s+)", re.M)
_PAREN = re.compile(r"\s*\(([^()]{1,80})\)")
_CYR, _LAT = re.compile(r"[А-Яа-яЁёІіЇїЄєҐґ]"), re.compile(r"[A-Za-z]")
_TERMINAL = re.compile(r"[.!?…:;]$")


def speakable(text: str, lang: str, glossary: dict[str, str] | None = None) -> str:
    """glossary = {original term: translation} remembered for the game (qa.terms.load_memory)."""
    t = _MARKER.sub("", text or "")
    t = _SUP.sub("", t)
    t = _MD.sub("", t)
    t = _BULLET.sub("", t)
    if lang != "en":     # "плитка (tile)": the original in Latin script would be read with Ukrainian sounds
        t = _PAREN.sub(lambda mm: "" if _LAT.search(mm.group(1)) and not _CYR.search(mm.group(1)) else mm.group(0), t)
        t = replace_terms(t, glossary or {})
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in t.splitlines()]
    lines = [ln if _TERMINAL.search(ln) else ln + "." for ln in lines if ln]
    out = " ".join(lines)
    if len(out) > MAX_CHARS:
        cut = out.rfind(". ", 0, MAX_CHARS)
        out = out[:cut + 1 if cut > 0 else MAX_CHARS]
    return out


def replace_terms(text: str, glossary: dict[str, str]) -> str:
    """Latin-script terms that have a Cyrillic translation -> the translation (longest first, whole words)."""
    pairs = sorted(((o, tr) for o, tr in glossary.items() if _LAT.search(o) and tr and _CYR.search(tr) and not _LAT.search(tr)),
                   key=lambda x: -len(x[0]))
    for o, tr in pairs:
        text = re.sub(rf"(?<![\w-]){re.escape(o)}(?![\w-])", lambda _m, tr=tr: tr, text, flags=re.I)
    return text


_NUM = re.compile(r"\d+(?:[.,]\d+)?")


def numbers_to_words(text: str, lang: str) -> str:
    try:
        from num2words import num2words
    except ImportError:
        return text

    def one(mm):
        v = mm.group(0).replace(",", ".")
        try:
            return num2words(float(v) if "." in v else int(v), lang=lang)
        except (NotImplementedError, ValueError, OverflowError):
            return mm.group(0)
    return _NUM.sub(one, text)


def _wav(x, sr: int) -> bytes:
    import numpy as np
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(np.asarray(x, np.float32).reshape(-1), -1, 1) * 32767).astype(np.int16).tobytes())
    return buf.getvalue()


class Holos:
    """HolosTTS (Ukrainian only): text -> stress marks -> IPA -> speech, sentence by sentence, 24 kHz."""
    SR = 24000
    _SENT = re.compile(r"(?<=[.!?…:;])\s+")

    def __init__(self):
        self._lock = threading.Lock()
        self._model = self._stress = None

    def available(self, lang: str) -> bool:
        s = get_settings()
        if lang != "uk" or not s.VOICE_TTS_ENABLED or s.VOICE_TTS_UK_ENGINE != "holos":
            return False
        try:
            import holos  # noqa: F401
            import ipa_uk  # noqa: F401
            import ukrainian_word_stress  # noqa: F401
            from huggingface_hub import try_to_load_from_cache
            return isinstance(try_to_load_from_cache(s.VOICE_HOLOS_MODEL, "holos.pt"), str)
        except Exception:  # noqa: BLE001
            return False

    def _load(self):
        if self._model is None:
            import torch
            from holos.models import HolosTTS
            from ukrainian_word_stress import Stressifier
            self._stress = Stressifier()
            self._model = HolosTTS(get_settings().VOICE_HOLOS_MODEL, device="cuda" if torch.cuda.is_available() else "cpu")
            # torch's default dtype is process-global: a model loaded at the same time in another thread with
            # torch_dtype=float16 (bge-m3, Whisper) can leave these modules half-precision -> force float32
            self._model.float()
            for p in self._stress.nlp.processors.values():
                for attr in ("_model", "model", "_trainer"):
                    o = getattr(p, attr, None)
                    if isinstance(o, torch.nn.Module):
                        o.float()
                    elif isinstance(getattr(o, "model", None), torch.nn.Module):
                        o.model.float()

    def synth(self, text: str, lang: str) -> bytes:
        import numpy as np
        import torch
        from unicodedata import normalize

        from ipa_uk import ipa
        voice = get_settings().VOICE_HOLOS_VOICE
        parts = []
        with self._lock:
            self._load()
            for snt in self._SENT.split(numbers_to_words(text, "uk")):
                snt = re.sub(r"[‐‑‒–—―−]", "-", normalize("NFKC", snt.strip()))
                if not snt:
                    continue
                if snt[-1] not in ".?!:-":
                    snt += "."
                with torch.inference_mode():
                    parts.append(self._model.generate(ipa(self._stress(snt)), voice=voice).squeeze().float().cpu().numpy())
        return _wav(np.concatenate(parts) if parts else np.zeros(1, np.float32), self.SR)


class Kokoro:
    """Kokoro-82M (hexgrad, Apache-2.0) for English: misaki G2P + StyleTTS2-style model, 24 kHz."""
    SR = 24000

    def __init__(self):
        self._lock = threading.Lock()
        self._pipe = None

    def available(self, lang: str) -> bool:
        s = get_settings()
        if lang != "en" or not s.VOICE_TTS_ENABLED or s.VOICE_TTS_EN_ENGINE != "kokoro":
            return False
        try:
            import kokoro  # noqa: F401
            from huggingface_hub import try_to_load_from_cache
            return isinstance(try_to_load_from_cache(s.VOICE_KOKORO_MODEL, "config.json"), str)
        except Exception:  # noqa: BLE001
            return False

    def _load(self):
        if self._pipe is None:
            import torch
            from kokoro import KPipeline
            s = get_settings()
            self._pipe = KPipeline(lang_code=s.VOICE_KOKORO_VOICE[0], repo_id=s.VOICE_KOKORO_MODEL,
                                   device="cuda" if torch.cuda.is_available() else "cpu")
            if self._pipe.model is not None:
                self._pipe.model.float()        # see Holos._load: the default dtype is process-global

    def synth(self, text: str, lang: str) -> bytes:
        import numpy as np
        with self._lock:
            self._load()
            parts = [np.asarray(a.cpu() if hasattr(a, "cpu") else a, np.float32)
                     for _, _, a in self._pipe(text, voice=get_settings().VOICE_KOKORO_VOICE) if a is not None]
        return _wav(np.concatenate(parts) if parts else np.zeros(1, np.float32), self.SR)


class Speaker:
    """Ukrainian: HolosTTS, English: Kokoro; Piper when those are not installed (chosen in
    runs/2026-11-30_tts_compare)."""

    def __init__(self):
        self.holos, self.kokoro, self.piper = Holos(), Kokoro(), Piper()

    def _main(self, lang: str):
        for e in (self.holos, self.kokoro):
            if e.available(lang):
                return e
        return None

    def engine_name(self, lang: str) -> str:
        s = get_settings()
        e = self._main(lang)
        if e is self.holos:
            return f"holos:{s.VOICE_HOLOS_VOICE}"
        if e is self.kokoro:
            return f"kokoro:{s.VOICE_KOKORO_VOICE}"
        return f"piper:{s.VOICE_TTS_UK if lang == 'uk' else s.VOICE_TTS_EN}:{s.VOICE_TTS_SPEAKER}"

    def available(self, lang: str) -> bool:
        return self._main(lang) is not None or self.piper.available(lang)

    def warm(self) -> None:
        for e, lang in ((self.holos, "uk"), (self.kokoro, "en")):
            if e.available(lang):
                with e._lock:
                    e._load()

    def synth(self, text: str, lang: str) -> bytes:
        return (self._main(lang) or self.piper).synth(text, lang)


class Piper:
    def __init__(self):
        self._voices: dict[str, object] = {}
        self._lock = threading.Lock()

    def voice_path(self, lang: str) -> Path | None:
        s = get_settings()
        name = {"uk": s.VOICE_TTS_UK, "en": s.VOICE_TTS_EN}.get(lang)
        if not name:
            return None
        hits = sorted(Path(s.VOICE_TTS_DIR).rglob(f"{name}.onnx")) if Path(s.VOICE_TTS_DIR).is_dir() else []
        return hits[0] if hits and hits[0].with_suffix(".onnx.json").exists() else None

    def available(self, lang: str) -> bool:
        if not get_settings().VOICE_TTS_ENABLED or self.voice_path(lang) is None:
            return False
        try:
            import piper  # noqa: F401
        except ImportError:
            return False
        return True

    def synth(self, text: str, lang: str) -> bytes:
        from piper import PiperVoice
        from piper.config import SynthesisConfig
        p = self.voice_path(lang)
        if p is None:
            raise LookupError(f"no voice for {lang}")
        with self._lock:
            v = self._voices.get(lang)
            if v is None:
                v = self._voices[lang] = PiperVoice.load(str(p))
            spk = get_settings().VOICE_TTS_SPEAKER if v.config.num_speakers > 1 else None
            buf = io.BytesIO()
            with wave.open(buf, "wb") as w:
                v.synthesize_wav(text, w, syn_config=SynthesisConfig(speaker_id=spk))
        return buf.getvalue()


_ENGINE: Speaker | None = None


def get_engine() -> Speaker:
    global _ENGINE
    if _ENGINE is None:
        _ENGINE = Speaker()
    return _ENGINE
