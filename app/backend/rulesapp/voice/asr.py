"""Speech recognition with Whisper large-v3-turbo (transformers, fp16 on the GPU when available). The model is loaded
on first use and kept; one recognition at a time."""
from __future__ import annotations

import io
import re
import logging
import threading
import time
import wave

import numpy as np

from ..config import get_settings

log = logging.getLogger("rulesapp.voice")
SR = 16000
PAD_SECONDS = 0.3
SILENCE_PEAK = 0.01            # peak amplitude below this = nothing was said (Whisper invents text on silence)
# letters of the Russian alphabet that Ukrainian does not have: Whisper sometimes writes Ukrainian speech in Russian
# spelling even with the language token "uk" ("четыре, пять" for "чотири, п'ять")
_NOT_UK = re.compile("[ыэъёЫЭЪЁ]")
# letters each app language may contain (punctuation, digits and spaces are always fine); a transcript with other
# letters was decoded in the wrong language ("It's að það var..." for Ukrainian "раз, два, три" decoded as English)
_LETTERS = {"uk": "a-zA-Zа-щьюяґєіїА-ЩЬЮЯҐЄІЇʼ'", "en": "a-zA-Z'"}
SURE_LANG = 0.9                # below this share of the language token both app languages are decoded and compared


def foreign_letters(text: str, lang: str) -> bool:
    """True when `text` has letters that `lang` does not use."""
    allowed = _LETTERS.get(lang)
    return bool(allowed) and any(ch.isalpha() and not re.match(f"[{allowed}]", ch) for ch in text)


class AudioError(ValueError):
    pass


def decode_wav(data: bytes, max_seconds: float) -> np.ndarray:
    """PCM WAV (8/16/32-bit int, any rate, mono or stereo) -> float32 mono at 16 kHz."""
    try:
        with wave.open(io.BytesIO(data)) as w:
            sr, ch, sw, n = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
            raw = w.readframes(n)
    except (wave.Error, EOFError) as e:
        raise AudioError(f"not a PCM WAV file: {e}") from e
    if n / max(sr, 1) > max_seconds:
        raise AudioError(f"recording is longer than {max_seconds:.0f} s")
    dt = {1: np.uint8, 2: np.int16, 4: np.int32}.get(sw)
    if dt is None:
        raise AudioError(f"unsupported sample width {sw}")
    x = np.frombuffer(raw, dt).astype(np.float32)
    x = (x - 128) / 128 if sw == 1 else x / float(2 ** (8 * sw - 1))
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    if sr != SR and len(x):
        x = np.interp(np.arange(0, len(x) * SR // sr) * sr / SR, np.arange(len(x)), x).astype(np.float32)
    return x


def is_silent(x: np.ndarray) -> bool:
    return not len(x) or float(np.abs(x).max()) < SILENCE_PEAK


class Whisper:
    def __init__(self, model_id: str | None = None):
        self.model_id = model_id or get_settings().VOICE_ASR_MODEL
        self._lock = threading.Lock()
        self._proc = self._model = None

    def _load(self):
        if self._model is None:
            import torch
            from transformers import WhisperForConditionalGeneration, WhisperProcessor
            t = time.time()
            self._dev = "cuda" if torch.cuda.is_available() else "cpu"
            self._dtype = torch.float16 if self._dev == "cuda" else torch.float32
            self._proc = WhisperProcessor.from_pretrained(self.model_id)
            self._model = WhisperForConditionalGeneration.from_pretrained(self.model_id, torch_dtype=self._dtype).to(self._dev).eval()
            log.info("whisper %s loaded on %s in %.1fs", self.model_id, self._dev, time.time() - t)

    def warm(self) -> None:
        with self._lock:
            self._load()

    def count_tokens(self, text: str) -> int:
        with self._lock:
            self._load()
            return len(self._proc.tokenizer(text, add_special_tokens=False).input_ids)

    def detect_language(self, audio: np.ndarray, langs: tuple[str, ...] = ("uk", "en")) -> str:
        """The most likely of `langs` for this recording (Whisper's language token, restricted to the app languages:
        a Ukrainian question full of English game terms must not come out as English, and the other way round)."""
        p = self.language_probs(audio, langs)
        return max(p, key=p.get)

    def language_probs(self, audio: np.ndarray, langs: tuple[str, ...] = ("uk", "en")) -> dict[str, float]:
        """Whisper's language-token probabilities renormalised over `langs`."""
        import torch
        audio = np.concatenate([np.zeros(int(PAD_SECONDS * SR), np.float32), audio])
        with self._lock:
            self._load()
            f = self._proc(audio, sampling_rate=SR, return_tensors="pt").input_features.to(self._dev, self._dtype)
            tok = self._proc.tokenizer
            sot = tok.convert_tokens_to_ids("<|startoftranscript|>")
            ids = [tok.convert_tokens_to_ids(f"<|{x}|>") for x in langs]
            with torch.inference_mode():
                logits = self._model(input_features=f, decoder_input_ids=torch.tensor([[sot]], device=self._dev)).logits[0, -1]
        p = torch.softmax(logits[ids].float(), -1).tolist()
        return dict(zip(langs, p))

    def transcribe(self, audio: np.ndarray, lang: str, hint: str | None = None) -> str:
        return self.transcribe_scored(audio, lang, hint)[0]

    def transcribe_scored(self, audio: np.ndarray, lang: str, hint: str | None = None) -> tuple[str, float]:
        """(text, mean log-probability of its tokens): how sure the model is of this reading in this language."""
        if is_silent(audio):
            return "", 0.0
        pad = np.zeros(int(PAD_SECONDS * SR), np.float32)    # speech that starts right at the click is not clipped
        audio = np.concatenate([pad, audio, pad])
        with self._lock:
            self._load()
            f = self._proc(audio, sampling_rate=SR, return_tensors="pt").input_features.to(self._dev, self._dtype)
            text, score = self._decode(f, lang, hint)
            if lang == "uk" and _NOT_UK.search(text):
                # slipped into Russian spelling: decode again with a Ukrainian-only prompt (the prompt decides the
                # spelling far more than the language token) and without the letters Ukrainian does not have
                uk_hint = uk_only_hint(hint)
                retry, score = self._decode(f, lang, uk_hint, ban=self._not_uk_tokens())
                log.info("ASR: Russian spelling %r, retried as %r", text[:80], retry[:80])
                text, hint = retry, uk_hint
        return _clean(text, hint), score

    def _decode(self, f, lang: str, hint: str | None, ban: list[list[int]] | None = None) -> tuple[str, float]:
        import torch
        kw = {"language": lang, "task": "transcribe", "return_dict_in_generate": True, "output_scores": True}
        if hint:
            kw["prompt_ids"] = self._proc.get_prompt_ids(hint, return_tensors="pt").to(self._dev)
        if ban:
            kw["bad_words_ids"] = ban
        with torch.inference_mode():
            out = self._model.generate(f, **kw)
            lp = self._model.compute_transition_scores(out.sequences, out.scores, normalize_logits=True)[0].float()
        lp = lp[torch.isfinite(lp)]
        score = float(lp.mean()) if lp.numel() else float("-inf")
        text = self._proc.batch_decode(out.sequences, skip_special_tokens=True)[0].strip()
        if hint and text.startswith(hint.strip()):          # older transformers return the prompt with the text
            text = text[len(hint.strip()):].strip()
        return text, score

    def _not_uk_tokens(self) -> list[list[int]]:
        if getattr(self, "_ban", None) is None:
            tok = self._proc.tokenizer
            self._ban = [[i] for t, i in tok.get_vocab().items() if _NOT_UK.search(tok.convert_tokens_to_string([t]))]
        return self._ban


def uk_only_hint(hint: str | None) -> str | None:
    """The comma-separated hint items written in Cyrillic (the Ukrainian names of the game terms), or None."""
    items = [x.strip() for x in (hint or "").rstrip(".").split(",")]
    uk = [x for x in items if re.search("[а-яіїєґА-ЯІЇЄҐ]", x) and not re.search("[A-Za-z]", x)]
    return ", ".join(uk) + "." if uk else None


def _clean(text: str, hint: str | None) -> str:
    if hint and text and text.rstrip(".").strip() in hint:   # nothing said: the model repeated its hint
        return ""
    return text


_ENGINE: Whisper | None = None


def get_engine() -> Whisper:
    global _ENGINE
    if _ENGINE is None:
        _ENGINE = Whisper()
    return _ENGINE
