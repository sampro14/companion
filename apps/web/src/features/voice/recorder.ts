import { Endpointer } from "./endpointer";
import { encodeWav } from "./wav";

const SAMPLE_RATE = 16_000;

/** `speechEndedAt` is on the performance.now() clock. Null audio means nobody spoke. */
export type Recording = { audio: Blob | null; speechEndedAt: number };

export type RecordingInProgress = {
  /** Resolves when the speaker stops, or after finish(). Never resolves after cancel(). */
  result: Promise<Recording>;
  finish(): void;
  cancel(): void;
};

/** Opens the microphone only for as long as the recording lasts. */
export async function startRecording(): Promise<RecordingInProgress> {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
  });
  const context = new AudioContext();
  const release = () => {
    stream.getTracks().forEach((track) => track.stop());
    if (context.state !== "closed") void context.close();
  };

  try {
    await context.audioWorklet.addModule("/recorder-worklet.js");
    const node = new AudioWorkletNode(context, "recorder");
    context.createMediaStreamSource(stream).connect(node);
    beep(context, 880);

    const chunks: Float32Array[] = [];
    const endpointer = new Endpointer();
    let done = false;
    let resolve: (recording: Recording) => void;
    const result = new Promise<Recording>((r) => (resolve = r));

    const end = async (heardNothing: boolean) => {
      if (done) return;
      done = true;
      const speechEndedAt = performance.now() - endpointer.quietMs;
      node.port.onmessage = null;
      stream.getTracks().forEach((track) => track.stop());
      beep(context, 587);
      const audio =
        heardNothing || chunks.length === 0
          ? null
          : encodeWav(await resample(chunks, context.sampleRate), SAMPLE_RATE);
      setTimeout(release, 200); // let the beep finish
      resolve({ audio, speechEndedAt });
    };

    node.port.onmessage = ({ data }: MessageEvent<Float32Array>) => {
      chunks.push(data);
      const reason = endpointer.add(loudness(data), (data.length / context.sampleRate) * 1000);
      if (reason) void end(reason === "silence");
    };

    return {
      result,
      finish: () => void end(false),
      cancel: () => {
        done = true;
        node.port.onmessage = null;
        release();
      },
    };
  } catch (error) {
    release();
    throw error;
  }
}

function loudness(samples: Float32Array): number {
  return Math.sqrt(samples.reduce((sum, s) => sum + s * s, 0) / samples.length);
}

/** Browsers record at their own rate, often 48 kHz. Let the browser convert it properly. */
async function resample(chunks: Float32Array[], from: number): Promise<Float32Array> {
  const length = chunks.reduce((sum, chunk) => sum + chunk.length, 0);
  const offline = new OfflineAudioContext(1, Math.ceil((length / from) * SAMPLE_RATE), SAMPLE_RATE);
  const buffer = offline.createBuffer(1, length, from);
  let offset = 0;
  for (const chunk of chunks) {
    buffer.getChannelData(0).set(chunk, offset);
    offset += chunk.length;
  }
  const source = offline.createBufferSource();
  source.buffer = buffer;
  source.connect(offline.destination);
  source.start();
  return (await offline.startRendering()).getChannelData(0);
}

/** High when listening starts, lower when it stops, so nobody has to look at the screen. */
function beep(context: AudioContext, frequency: number) {
  const oscillator = new OscillatorNode(context, { frequency });
  const gain = new GainNode(context, { gain: 0.08 });
  oscillator.connect(gain).connect(context.destination);
  oscillator.start();
  oscillator.stop(context.currentTime + 0.12);
}
