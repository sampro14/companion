// Passes microphone samples to the page in chunks of about 40 ms.
class Recorder extends AudioWorkletProcessor {
  #chunk = new Float32Array(Math.round(sampleRate * 0.04));
  #filled = 0;

  process([input]) {
    for (const sample of input[0] ?? []) {
      this.#chunk[this.#filled++] = sample;
      if (this.#filled === this.#chunk.length) {
        this.port.postMessage(this.#chunk.slice());
        this.#filled = 0;
      }
    }
    return true;
  }
}
registerProcessor("recorder", Recorder);
