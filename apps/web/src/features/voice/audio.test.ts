import { describe, expect, test } from "vitest";

import { Endpointer } from "./endpointer";
import { encodeWav } from "./wav";

/** Feed [level, seconds] pairs in 40 ms chunks; return why and when it ended. */
function run(...parts: [level: number, seconds: number][]) {
  const endpointer = new Endpointer();
  let elapsed = 0;
  for (const [level, seconds] of parts) {
    for (let i = 0; i < seconds * 25; i++) {
      elapsed += 40;
      const reason = endpointer.add(level, 40);
      if (reason) return { reason, seconds: elapsed / 1000, quietMs: endpointer.quietMs };
    }
  }
  return null;
}

describe("deciding when someone has finished", () => {
  test("ends shortly after speech stops", () => {
    expect(run([0.002, 1], [0.1, 2], [0.002, 3])).toEqual({
      reason: "finished",
      seconds: 4.2,
      quietMs: 1200,
    });
  });

  test("a short pause does not end it", () => {
    expect(run([0.002, 0.5], [0.1, 1], [0.002, 0.8], [0.1, 1])).toBeNull();
  });

  test("gives up if nobody speaks, even in a noisy room", () => {
    expect(run([0.002, 10])?.reason).toBe("silence");
    expect(run([0.05, 10])?.reason).toBe("silence");
  });

  test("ends in a noisy room once speech drops back to the background", () => {
    expect(run([0.03, 1], [0.2, 2], [0.03, 3])?.seconds).toBe(4.2);
  });

  test("never runs past thirty seconds", () => {
    const talkingWithPauses = Array.from({ length: 80 }, (_, i): [number, number] => [
      i % 2 ? 0.002 : 0.1,
      0.6,
    ]);
    expect(run([0.002, 0.2], ...talkingWithPauses)?.seconds).toBe(30);
  });
});

test("writes a WAV header and clips loud samples", async () => {
  const blob = encodeWav(new Float32Array([0, 2, -2]), 16_000);
  const view = new DataView(await blob.arrayBuffer());
  expect(view.byteLength).toBe(50);
  expect(view.getUint32(24, true)).toBe(16_000);
  expect([44, 46, 48].map((offset) => view.getInt16(offset, true))).toEqual([0, 32767, -32767]);
});
