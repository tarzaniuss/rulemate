"""TTS comparison, part 3 (English; runs/2026-11-30_tts_compare): Piper en_US-lessac-medium vs Kokoro-82M voices on the
same two English answers; Whisper large-v3-turbo transcribes the synthetic speech back (language en, no hint) -> word
error rate = intelligibility. Audio -> cache/voice/compare/en_*.wav (outside git).

  python scripts/system_tts_compare_en.py"""
from __future__ import annotations

import io
import json
import sys
import time
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app" / "backend")]
import numpy as np  # noqa: E402

OUT = ROOT / "cache" / "voice" / "compare"
RUN = ROOT / "runs" / "2026-11-30_tts_compare"
TEXTS = [
    "When a seven is rolled, every player who holds more than seven resource cards must choose half of them, rounded "
    "down, and return them to the bank. Then the player who rolled moves the robber to a new hex and steals one random "
    "resource card from an opponent with a settlement or city next to that hex.",
    "To play a bird, pay its food cost from your supply and place it in the leftmost empty slot of a matching habitat. "
    "Each column also has an egg cost, so the third and fourth birds in a row need eggs as well.",
]
KOKORO = ["af_heart", "af_bella", "af_nicole", "af_sarah", "am_michael", "am_fenrir", "am_puck", "bf_emma", "bm_george",
          "bm_fable"]


def save(name: str, x: np.ndarray, sr: int) -> None:
    with wave.open(str(OUT / f"{name}.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())


def wer(r: str, h: str) -> tuple[int, int]:
    from ragrules.textnorm import normalize
    r, h = normalize(r).split(), normalize(h).split()
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        p, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            c = min(d[j] + 1, d[j - 1] + 1, p + (r[i - 1] != h[j - 1]))
            p, d[j] = d[j], c
    return d[len(h)], len(r)


def main() -> None:
    from kokoro import KPipeline
    from piper import PiperVoice

    from rulesapp.voice import asr
    OUT.mkdir(parents=True, exist_ok=True)
    engines = {}
    pv = PiperVoice.load(str(ROOT / "cache/voice/piper/en/en_US/lessac/medium/en_US-lessac-medium.onnx"))

    def piper(t):
        b = io.BytesIO()
        with wave.open(b, "wb") as w:
            pv.synthesize_wav(t, w)
        b.seek(0)
        with wave.open(b) as w:
            return np.frombuffer(w.readframes(w.getnframes()), np.int16) / 32768, w.getframerate()
    engines["piper_lessac"] = piper
    pipes = {"a": KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M"), "b": KPipeline(lang_code="b", repo_id="hexgrad/Kokoro-82M")}
    for v in KOKORO:
        def kok(t, v=v):
            return np.concatenate([np.asarray(a) for _, _, a in pipes[v[0]](t, voice=v)]), 24000
        engines[f"kokoro_{v}"] = kok
    engines["kokoro_af_heart"](TEXTS[1])           # warm-up
    eng = asr.get_engine()
    res = {}
    for name, fn in engines.items():
        e = n = 0
        st = au = 0.0
        for i, t in enumerate(TEXTS):
            t0 = time.time()
            x, sr = fn(t)
            st += time.time() - t0
            au += len(x) / sr
            save(f"en_{name}_{i + 1}", x, sr)
            x16 = np.interp(np.arange(0, len(x) * 16000 // sr) * sr / 16000, np.arange(len(x)), x).astype(np.float32)
            ee, nn = wer(t, eng.transcribe(x16, "en"))
            e, n = e + ee, n + nn
        res[name] = {"errors": e, "words": n, "synth_s": round(st, 2), "audio_s": round(au, 1), "file": f"en_{name}"}
        print(f"{name}: {e}/{n} = {e / n:.1%}, synth {st:.2f}s for {au:.0f}s audio", flush=True)
    RUN.mkdir(parents=True, exist_ok=True)
    (RUN / "results_en.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    L = ["", "## English (scripts/system_tts_compare_en.py)", "", "| voice | word errors | synthesis s / audio s |", "|---|---|---|"]
    L += [f"| {k} | {x['errors']}/{x['words']} ({x['errors'] / x['words']:.1%}) | {x['synth_s']} / {x['audio_s']:.0f} |"
          for k, x in sorted(res.items(), key=lambda kv: (kv[1]["errors"], kv[0]))]
    with open(RUN / "summary.md", "a", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
