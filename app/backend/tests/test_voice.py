"""Voice: WAV decoding, speakable text, the recogniser hint, endpoints with fake engines (no models loaded)."""
from __future__ import annotations

import io
import wave

import numpy as np
import pytest

from rulesapp.voice import asr, hints, tts


def wav_bytes(x: np.ndarray, sr: int = 16000, ch: int = 1) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(ch)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())
    return buf.getvalue()


def tone(sec=1.0, sr=16000, amp=0.3):
    t = np.arange(int(sec * sr)) / sr
    return (amp * np.sin(2 * np.pi * 220 * t)).astype(np.float32)


def test_decode_wav_resamples_and_mixes():
    x = asr.decode_wav(wav_bytes(tone(1.0, 48000), 48000), 60)
    assert abs(len(x) - 16000) <= 1 and 0.25 < np.abs(x).max() <= 0.31
    st = np.stack([tone(0.5), tone(0.5)], axis=1).reshape(-1)
    assert len(asr.decode_wav(wav_bytes(st, 16000, 2), 60)) == 8000
    with pytest.raises(asr.AudioError):
        asr.decode_wav(b"not a wav", 60)
    with pytest.raises(asr.AudioError):
        asr.decode_wav(wav_bytes(tone(3.0)), 2)


def test_silence_is_not_sent_to_the_model():
    assert asr.is_silent(np.zeros(16000, np.float32)) and asr.is_silent(np.array([], np.float32))
    assert not asr.is_silent(tone())


def test_uk_only_hint():
    h = "Catan, Resource cards, Карти ресурсів, Settlements, Поселення, Піддані (міпли), Манатки (Items)."
    assert asr.uk_only_hint(h) == "Карти ресурсів, Поселення, Піддані (міпли)."
    assert asr.uk_only_hint("Catan, Roads.") is None and asr.uk_only_hint(None) is None


class _FakeWhisper(asr.Whisper):
    """Decoding replaced: the first pass slips into Russian spelling, the retry (with banned letters) does not."""

    def __init__(self, first):
        super().__init__("none")
        self.first, self.calls = first, []

    def _load(self):
        self._dev, self._dtype = "cpu", None
        self._proc = lambda *a, **k: type("F", (), {"input_features": type("T", (), {"to": lambda *a: None})()})()
        self._model = object()

    def _not_uk_tokens(self):
        return [[1]]

    def _decode(self, f, lang, hint, ban=None):
        self.calls.append((hint, bool(ban)))
        return ("Раз, два, три, чотири, п'ять." if ban else self.first), -0.1


def test_russian_spelling_is_decoded_again_in_ukrainian():
    w = _FakeWhisper("Раз, два, три, четыре, пять.")
    assert w.transcribe(tone(), "uk", "Catan, Roads, Дороги.") == "Раз, два, три, чотири, п'ять."
    assert w.calls == [("Catan, Roads, Дороги.", False), ("Дороги.", True)]
    w = _FakeWhisper("Скільки карт роздати?")                 # Ukrainian spelling: one pass only
    assert w.transcribe(tone(), "uk", "Catan.") == "Скільки карт роздати?" and len(w.calls) == 1
    w = _FakeWhisper("Как дела?")                              # English recognition is never retried
    assert w.transcribe(tone(), "en", None) == "Как дела?" and len(w.calls) == 1


def test_speakable_drops_markers_markdown_and_latin_originals():
    text = "**Хід гравця**\n- Візьміть плитку (tile) і покладіть її [1].\n- Міпла (meeple, фішка) ставлять [2, 3]\n1. Рахунок²"
    assert tts.speakable(text, "uk") == ("Хід гравця. Візьміть плитку і покладіть її. "
                                         "Міпла (meeple, фішка) ставлять. 1. Рахунок.")
    assert tts.speakable("Place a tile (tile) [1]", "en") == "Place a tile (tile)."


def test_speakable_replaces_known_latin_terms():
    g = {"Build": "Будування", "meeple": "міпл", "Wingspan": "", "tile": "tile"}
    assert tts.speakable("Дія Build дозволяє [1]. Покладіть Meeple (meeple) на тайл, build-up лишається.", "uk", g) ==         "Дія Будування дозволяє. Покладіть міпл на тайл, build-up лишається."
    assert tts.speakable("Use Build", "en", g) == "Use Build."


def test_numbers_to_words():
    pytest.importorskip("num2words")
    assert tts.numbers_to_words("Візьміть 3 карти, потім 2,5 очка.", "uk") == "Візьміть три карти, потім два кома п'ять очка."


def test_speaker_falls_back_to_piper(monkeypatch):
    sp = tts.Speaker()
    monkeypatch.setattr(sp.kokoro, "available", lambda lang: False)
    monkeypatch.setattr(sp.holos, "available", lambda lang: False)
    monkeypatch.setattr(sp.piper, "available", lambda lang: True)
    monkeypatch.setattr(sp.piper, "synth", lambda text, lang: b"piper")
    assert sp.available("uk") and sp.synth("x", "uk") == b"piper" and sp.engine_name("uk").startswith("piper:")
    monkeypatch.setattr(sp.holos, "available", lambda lang: lang == "uk")
    monkeypatch.setattr(sp.holos, "synth", lambda text, lang: b"holos")
    assert sp.synth("x", "uk") == b"holos" and sp.synth("x", "en") == b"piper" and sp.engine_name("uk").startswith("holos:")


def test_hint_fits_token_budget():
    terms = [f"term{i}" for i in range(500)]
    h = hints.build_hint("Каркасон", terms, "uk", lambda s: len(s.split()))
    assert h.startswith("Каркасон, term0, term1") and h.endswith(".")
    assert len(h.split()) <= hints.MAX_TOKENS
    assert hints.build_hint("X", [], "en", len) == "X." and hints.build_hint("", [], "en", len) == ""


class FakeASR:
    def __init__(self):
        self.calls = []

    def count_tokens(self, s):
        return len(s.split())

    def detect_language(self, audio, langs=("uk", "en")):
        return "en" if len(audio) > 20000 else "uk"

    def transcribe(self, audio, lang, hint=None):
        self.calls.append((len(audio), lang, hint))
        return "" if asr.is_silent(audio) else "Скільки карт на руці?"


class FakeTTS:
    def __init__(self):
        self.texts = []

    def available(self, lang):
        return lang == "uk"

    def synth(self, text, lang):
        self.texts.append(text)
        return wav_bytes(tone(0.1))


@pytest.fixture()
def db():
    from sqlalchemy import text
    from sqlalchemy.orm import Session

    from rulesapp.db import Base, get_engine
    eng = get_engine()
    Base.metadata.create_all(eng)

    def clean(s):
        s.execute(text("DELETE FROM games WHERE slug='voice-test'"))
        s.commit()
    with Session(eng, expire_on_commit=False) as s:
        clean(s)
        yield s
        s.rollback()
        clean(s)


@pytest.fixture
def client(db, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from rulesapp import models as m
    from rulesapp.config import get_settings
    from rulesapp.main import create_app
    from rulesapp.voice import api as vapi
    monkeypatch.setattr(get_settings(), "CACHE_DIR", tmp_path)
    g = m.Game(slug="voice-test", title="Каркасон", status=m.GameStatus.ready)
    db.add(g)
    db.flush()
    conv = m.Conversation(game_id=g.id, documents_key="k")
    db.add(conv)
    db.flush()
    msg = m.Message(conversation_id=conv.id, role=m.MessageRole.assistant, text="Візьміть плитку (tile) [1].", lang="uk")
    db.add(msg)
    db.commit()
    fa, ft = FakeASR(), FakeTTS()
    app = create_app()
    app.dependency_overrides[vapi.get_asr] = lambda: fa
    app.dependency_overrides[vapi.get_tts] = lambda: ft
    return TestClient(app), g.id, msg.id, fa, ft, tmp_path


def test_voice_endpoints(client):
    c, gid, mid, fa, ft, tmp_path = client
    assert c.get("/api/voice/status").json() == {"asr": True, "tts": ["uk"]}
    r = c.post(f"/api/games/{gid}/transcribe?lang=uk", content=wav_bytes(tone(1.5)), headers={"content-type": "audio/wav"})
    assert r.status_code == 200, r.text
    assert r.json() == {"text": "Скільки карт на руці?", "seconds": 1.5, "hinted": True, "lang": "uk"}
    assert fa.calls[-1][1] == "uk" and fa.calls[-1][2].startswith("Каркасон")   # an explicit language is used as given
    r2 = c.post(f"/api/games/{gid}/transcribe", content=wav_bytes(tone(1.5)))
    assert r2.json()["lang"] == "en" and fa.calls[-1][1] == "en"   # auto (default): the detected language
    assert not (tmp_path / "voice" / "eval").exists()          # recordings are not kept unless switched on
    silent = c.post(f"/api/games/{gid}/transcribe", content=wav_bytes(np.zeros(8000, np.float32)))
    assert silent.json()["text"] == ""
    assert c.post(f"/api/games/{gid}/transcribe", content=b"junk").status_code == 422
    assert c.post("/api/games/999999/transcribe", content=wav_bytes(tone())).status_code == 404
    s = c.get(f"/api/messages/{mid}/speech")
    assert s.status_code == 200 and s.headers["content-type"] == "audio/wav" and s.content[:4] == b"RIFF"
    assert ft.texts == ["Візьміть плитку."]
    assert c.get(f"/api/messages/{mid}/speech").status_code == 200 and len(ft.texts) == 1   # cached file
    assert c.get("/api/messages/999999/speech").status_code == 404


def test_transcribe_unavailable(client):
    c, gid, *_ = client
    from rulesapp.voice import api as vapi
    c.app.dependency_overrides[vapi.get_asr] = lambda: None
    assert c.get("/api/voice/status").json()["asr"] is False
    assert c.post(f"/api/games/{gid}/transcribe", content=wav_bytes(tone())).status_code == 404


def test_recordings_kept_for_evaluation(client, monkeypatch):
    from rulesapp.config import get_settings
    c, gid, _, _, _, tmp_path = client
    monkeypatch.setattr(get_settings(), "VOICE_SAVE_RECORDINGS", True)
    c.post(f"/api/games/{gid}/transcribe", content=wav_bytes(tone()))
    files = sorted(p.suffix for p in (tmp_path / "voice" / "eval").iterdir())
    assert files == [".json", ".wav"]


def test_speaker_uses_kokoro_for_english(monkeypatch):
    sp = tts.Speaker()
    monkeypatch.setattr(sp.holos, "available", lambda lang: lang == "uk")
    monkeypatch.setattr(sp.kokoro, "available", lambda lang: lang == "en")
    monkeypatch.setattr(sp.kokoro, "synth", lambda text, lang: b"kokoro")
    monkeypatch.setattr(sp.holos, "synth", lambda text, lang: b"holos")
    assert sp.synth("x", "en") == b"kokoro" and sp.synth("x", "uk") == b"holos"
    assert sp.engine_name("en").startswith("kokoro:")


def test_foreign_letters():
    assert asr.foreign_letters("It's að það var í því þeirra.", "en")
    assert not asr.foreign_letters("How many cards? 3, 4.", "en")
    assert not asr.foreign_letters("Скільки карт? Roads і м'яч, п’ять.", "uk")
    assert asr.foreign_letters("Ça va?", "uk")


class _ScoredASR:
    """language_probs + transcribe_scored as the real engine has; readings given per language."""

    def __init__(self, probs, readings):
        self.probs, self.readings, self.calls = probs, readings, []

    def language_probs(self, audio, langs=("uk", "en")):
        return self.probs

    def transcribe_scored(self, audio, lang, hint=None):
        self.calls.append((lang, hint))
        return self.readings[lang]


def test_auto_language_sure_decodes_once():
    from rulesapp.voice.api import _auto_transcribe
    e = _ScoredASR({"uk": 0.97, "en": 0.03}, {"uk": ("Скільки карт?", -0.2), "en": ("How many?", -0.1)})
    assert _auto_transcribe(e, tone(), lambda c: f"hint-{c}") == ("uk", "Скільки карт?", "hint-uk")
    assert e.calls == [("uk", "hint-uk")]


def test_auto_language_unsure_or_foreign_decodes_both():
    from rulesapp.voice.api import _auto_transcribe
    # the reported case: English won the token, the English reading is Icelandic-looking nonsense
    e = _ScoredASR({"uk": 0.45, "en": 0.55}, {"uk": ("Раз, два, три.", -0.9), "en": ("It's að það var í því.", -0.3)})
    assert _auto_transcribe(e, tone(), lambda c: None)[:2] == ("uk", "Раз, два, три.")
    assert [c[0] for c in e.calls] == ["en", "uk"]
    # sure of the token, but the reading has foreign letters: still compared
    e = _ScoredASR({"uk": 0.05, "en": 0.95}, {"uk": ("Три.", -0.8), "en": ("Þrí.", -0.2)})
    assert _auto_transcribe(e, tone(), lambda c: None)[:2] == ("uk", "Три.")
    # unsure, both clean: the more confident reading wins
    e = _ScoredASR({"uk": 0.6, "en": 0.4}, {"uk": ("Дякую.", -1.4), "en": ("Draw two.", -0.2)})
    assert _auto_transcribe(e, tone(), lambda c: None)[:2] == ("en", "Draw two.")
