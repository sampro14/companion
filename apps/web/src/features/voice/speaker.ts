export type Speech = {
  /** True only if every word was spoken: false if stopped, or if this browser can't speak. */
  finished: Promise<boolean>;
  stop(): void;
};

/** Read text aloud with the browser's voice, preferring an Indian English one. */
export function speak(text: string): Speech {
  if (!("speechSynthesis" in window)) return { finished: Promise.resolve(false), stop() {} };

  const utterance = new SpeechSynthesisUtterance(text);
  const voices = speechSynthesis.getVoices();
  utterance.lang = "en-IN";
  utterance.voice =
    voices.find((voice) => voice.lang.replace("_", "-") === "en-IN") ??
    voices.find((voice) => voice.lang.startsWith("en")) ??
    null;

  let settle: (finished: boolean) => void;
  const finished = new Promise<boolean>((resolve) => (settle = resolve));
  // Some browsers accept text and then never speak or report an error.
  const timeout = setTimeout(() => stop(), 5_000 + text.length * 150);
  const done = (completed: boolean) => {
    clearTimeout(timeout);
    settle(completed);
  };
  const stop = () => {
    done(false);
    speechSynthesis.cancel();
  };
  utterance.onend = () => done(true);
  utterance.onerror = () => done(false);
  speechSynthesis.cancel();
  speechSynthesis.speak(utterance);
  return { finished, stop };
}
