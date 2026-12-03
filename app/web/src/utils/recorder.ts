// Microphone recording to a 16 kHz mono 16-bit WAV (what the speech recogniser expects; no codec needed on the server).

export const TARGET_RATE = 16000;

export type Recording = { stop: () => Promise<Blob>; cancel: () => void };

export async function startRecording(): Promise<Recording> {
  // no browser noise suppression / echo cancellation: they are tuned for calls and muffle speech for the recogniser
  // (Whisper copes with background noise itself); nothing plays while the question is recorded
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: false, noiseSuppression: false, autoGainControl: true },
  });
  const track = stream.getAudioTracks()[0];
  if (track) console.info('[voice] microphone:', track.label, track.getSettings());
  const ctx = new AudioContext();
  const src = ctx.createMediaStreamSource(stream);
  // ScriptProcessorNode: deprecated but supported everywhere and enough for a short question
  const node = ctx.createScriptProcessor(4096, 1, 1);
  const chunks: Float32Array[] = [];
  let total = 0;
  node.onaudioprocess = (e) => {
    const x = e.inputBuffer.getChannelData(0);
    chunks.push(new Float32Array(x));
    total += x.length;
  };
  src.connect(node);
  node.connect(ctx.destination);

  const close = () => {
    node.disconnect();
    src.disconnect();
    stream.getTracks().forEach((t) => t.stop());
    void ctx.close();
  };
  return {
    cancel: close,
    stop: async () => {
      const rate = ctx.sampleRate;
      close();
      const all = new Float32Array(total);
      let o = 0;
      for (const c of chunks) {
        all.set(c, o);
        o += c.length;
      }
      return encodeWav(await resample(all, rate, TARGET_RATE), TARGET_RATE);
    },
  };
}

async function resample(x: Float32Array<ArrayBuffer>, from: number, to: number): Promise<Float32Array<ArrayBuffer>> {
  if (from === to || x.length === 0) return x;
  const len = Math.max(1, Math.round((x.length * to) / from));
  const off = new OfflineAudioContext(1, len, to);
  const buf = off.createBuffer(1, x.length, from);
  buf.copyToChannel(x, 0);
  const s = off.createBufferSource();
  s.buffer = buf;
  s.connect(off.destination);
  s.start();
  return new Float32Array((await off.startRendering()).getChannelData(0));
}

export function encodeWav(x: Float32Array, rate: number): Blob {
  const out = new DataView(new ArrayBuffer(44 + x.length * 2));
  const str = (o: number, s: string) => [...s].forEach((ch, i) => out.setUint8(o + i, ch.charCodeAt(0)));
  str(0, 'RIFF');
  out.setUint32(4, 36 + x.length * 2, true);
  str(8, 'WAVE');
  str(12, 'fmt ');
  out.setUint32(16, 16, true);
  out.setUint16(20, 1, true);
  out.setUint16(22, 1, true);
  out.setUint32(24, rate, true);
  out.setUint32(28, rate * 2, true);
  out.setUint16(32, 2, true);
  out.setUint16(34, 16, true);
  str(36, 'data');
  out.setUint32(40, x.length * 2, true);
  for (let i = 0; i < x.length; i++) {
    const v = Math.max(-1, Math.min(1, x[i]));
    out.setInt16(44 + i * 2, v < 0 ? v * 0x8000 : v * 0x7fff, true);
  }
  return new Blob([out.buffer], { type: 'audio/wav' });
}
