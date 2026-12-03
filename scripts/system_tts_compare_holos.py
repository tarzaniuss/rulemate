"""TTS comparison, part 2: every HolosTTS preset voice on the same texts (cache/voice/compare/texts.json written from
part 1), same intelligibility measure. python scripts/system_tts_compare_holos.py"""
import sys, time, json, re, wave
sys.stdout.reconfigure(encoding="utf-8"); sys.path[:0] = ["./src", "./app/backend"]
import numpy as np, torch
from unicodedata import normalize as un
from ipa_uk import ipa
from ukrainian_word_stress import Stressifier
from holos.models import HolosTTS

OUT = "./cache/voice/compare"
TEXTS = json.load(open(OUT + "/texts.json", encoding="utf-8"))
st = Stressifier(); m = HolosTTS("patriotyk/HolosTTS", device="cuda")
def sentences(t):
    return [s for s in re.split(r"(?<=[.!?…:])\s+", t) if s.strip()]
def synth(t, v):
    parts = []
    for s in sentences(t):
        s = re.sub(r"[‐‑‒–—―−]", "-", un("NFKC", s.strip()))
        if s[-1] not in ".?!:-": s += "."
        with torch.inference_mode():
            parts.append(m.generate(ipa(st(s)), voice=v, speed=1.0).squeeze().float().cpu().numpy())
    return np.concatenate(parts)
from rulesapp.voice import asr
from ragrules.textnorm import normalize
eng = asr.get_engine()
def wer(r, h):
    r, h = normalize(r).split(), normalize(h).split(); d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        p, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            c = min(d[j] + 1, d[j - 1] + 1, p + (r[i - 1] != h[j - 1])); p, d[j] = d[j], c
    return d[len(h)], len(r)
synth(TEXTS[1], m.list_voices()[0])   # warm-up
res = {}
for v in m.list_voices():
    e = n = 0; tt = au = 0
    for i, t in enumerate(TEXTS):
        t0 = time.time(); x = synth(t, v); tt += time.time() - t0; au += len(x) / 24000
        x16 = np.interp(np.arange(0, len(x) * 16000 // 24000) * 1.5, np.arange(len(x)), x).astype(np.float32)
        ee, nn = wer(t, eng.transcribe(x16, "uk")); e += ee; n += nn
        name = "holos_" + re.sub(r"\W+", "_", v)
        with wave.open(f"{OUT}/{name}_{i+1}.wav", "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())
    res[v] = {"wer": round(e / n, 4), "errors": e, "words": n, "synth_s": round(tt, 2), "audio_s": round(au, 1), "file": name}
    print(f"{v}: WER {e}/{n} = {e/n:.1%}, synth {tt:.2f}s for {au:.0f}s audio", flush=True)
json.dump(res, open(OUT + "/holos_results.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
