// Keep each request below the 30-second speech endpoint limit.
// Use independent WAV files. Raw MediaRecorder fragments lack container headers.
const rate = 16000;

function wav(samples: Float32Array) {
  const bytes = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(bytes);
  const label = (offset: number, text: string) => {
    for (let i = 0; i < text.length; i++) view.setUint8(offset + i, text.charCodeAt(i));
  };
  label(0, "RIFF");
  view.setUint32(4, bytes.byteLength - 8, true);
  label(8, "WAVEfmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, rate, true);
  view.setUint32(28, rate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  label(36, "data");
  view.setUint32(40, bytes.byteLength - 44, true);
  for (let i = 0; i < samples.length; i++) {
    view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, samples[i])) * 32767, true);
  }
  return new Blob([bytes], { type: "audio/wav" });
}

export function* segments(mono: Float32Array) {
  for (let start = 0; start < mono.length;) {
    let end = mono.length;
    if (end - start > 29 * rate) {
      // Prefer a quiet 100 ms window, avoiding very short trailing segments.
      let best = Infinity;
      for (let i = start + 24 * rate; i < start + 28 * rate; i += rate / 10) {
        let energy = 0;
        for (let j = i; j < i + rate / 10; j++) energy += mono[j] ** 2;
        if (energy <= best) {
          best = energy;
          end = i + rate / 20;
        }
      }
    }
    yield wav(mono.subarray(start, end));
    start = end;
  }
}

export async function decodeLongAudio(blob: Blob) {
  if (blob.size > 25 * 1024 * 1024) throw new Error("Audio exceeds 25 MB. Split or trim the recording.");
  try {
    const ctx = new OfflineAudioContext(1, 1, rate);
    const audio = await ctx.decodeAudioData(await blob.arrayBuffer());
    if (audio.duration <= 29) return;
    const mono = new Float32Array(audio.length);
    for (let c = 0; c < audio.numberOfChannels; c++) {
      const samples = audio.getChannelData(c);
      for (let i = 0; i < mono.length; i++) mono[i] += samples[i] / audio.numberOfChannels;
    }
    return mono;
  } catch {
    // Unsupported browser decoder. Let the server try the original format.
    return;
  }
}
