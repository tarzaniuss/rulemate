"""TTS comparison, part 1 (run 2026-11-30, runs/2026-11-30_tts_compare): Piper voices and tts_uk synthesise the same two
answers; Whisper large-v3-turbo transcribes them back (no hint) -> word error rate = intelligibility. Audio goes to
cache/voice/compare (outside git). Run from the repo root: python scripts/system_tts_compare.py"""
import sys, os, io, time, wave, json
sys.stdout.reconfigure(encoding="utf-8"); sys.path[:0] = ["./src", "./app/backend"]
import numpy as np
OUT = "./cache/voice/compare"
TEXTS = [
 "За завершені монастирі міпли не отримують додаткових бонусів, проте сам монастир приносить переможні очки за тайли, з яких він складається. Під час підрахунку за завершений монастир ви отримуєте по одному очку за кожен тайл, що його оточує, включно із самим тайлом монастиря. Після цього міпл, який виконував роль ченця, повертається до вашого запасу.",
 "Уночі ведучий будить мафію, і мафіозі мовчки обирають жертву. Потім прокидається шериф і перевіряє одного гравця: ведучий жестом показує, чи це мафія.",
]
def write(name, x, sr):
    x = np.clip(np.asarray(x, np.float32).reshape(-1), -1, 1)
    with wave.open(f"{OUT}/{name}.wav", "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((x * 32767).astype(np.int16).tobytes())
    return x, sr
res = {}
def run(name, fn):
    for i, t in enumerate(TEXTS):
        t0 = time.time(); x, sr = fn(t); dt = time.time() - t0
        write(f"{name}_{i+1}", x, sr)
        res.setdefault(name, []).append({"sec": round(len(x) / sr, 1), "synth_s": round(dt, 2)})
        print(name, i + 1, round(dt, 2), "s for", round(len(x) / sr, 1), "s audio", flush=True)
# Piper voices
from piper import PiperVoice
from piper.config import SynthesisConfig
R = "./cache/voice/piper/uk/uk_UA/"
def piper(path, spk=None):
    v = PiperVoice.load(R + path)
    def f(t):
        b = io.BytesIO()
        with wave.open(b, "wb") as w:
            v.synthesize_wav(t, w, syn_config=SynthesisConfig(speaker_id=spk))
        b.seek(0)
        with wave.open(b) as w:
            return np.frombuffer(w.readframes(w.getnframes()), np.int16) / 32768, w.getframerate()
    return f
for spk in range(3):
    run(f"piper_medium_spk{spk}", piper("ukrainian_tts/medium/uk_UA-ukrainian_tts-medium.onnx", spk))
run("piper_serhiy_high", piper("serhiy/high/serhiy.onnx"))
# tts_uk (RAD-TTS++ + Vocos)
os.chdir("./cache/voice/tts_uk")
from tts_uk.inference import synthesis
for v in ("tetiana", "mykyta", "lada"):
    def f(t, v=v):
        _, wav, _ = synthesis(text=t, voice=v, n_takes=1, use_latest_take=False, token_dur_scaling=1, f0_mean=0, f0_std=0,
                              energy_mean=0, energy_std=0, sigma_decoder=0.8, sigma_token_duration=0.666, sigma_f0=1, sigma_energy=1)
        return wav[0].float().cpu().numpy(), 44100
    run(f"ttsuk_{v}", f)
# intelligibility: Whisper transcribes the synthetic speech back (no hint)
from rulesapp.voice import asr
from ragrules.textnorm import normalize
eng = asr.get_engine()
def wer(r, h):
    r, h = normalize(r).split(), normalize(h).split()
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        p, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            c = min(d[j] + 1, d[j - 1] + 1, p + (r[i - 1] != h[j - 1])); p, d[j] = d[j], c
    return d[len(h)], len(r)
for name, items in res.items():
    e = n = 0
    for i, t in enumerate(TEXTS):
        with open(f"{OUT}/{name}_{i+1}.wav", "rb") as fh:
            a = asr.decode_wav(fh.read(), 600)
        h = eng.transcribe(a, "uk"); ee, nn = wer(t, h); e += ee; n += nn
        items[i]["heard"] = h
    print(f"{name}: WER {e}/{n} = {e/n:.1%}, synth time {sum(x['synth_s'] for x in items):.1f}s for {sum(x['sec'] for x in items):.0f}s audio")
json.dump(res, open(f"{OUT}/results.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
