"use client";

import { useEffect, useRef } from "react";

const BARS = 48;
const FRAME_MS = 40;

/** The loudness of the microphone or recording over the last two seconds. */
export function SoundWave({ getLevel, isActive }: { getLevel: () => number; isActive: boolean }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const context = canvas?.getContext("2d");
    if (!canvas || !context) return;
    const levels = new Array<number>(BARS).fill(0);

    const draw = () => {
      levels.push(getLevel());
      levels.shift();
      const { width, height } = canvas;
      const step = width / BARS;
      context.clearRect(0, 0, width, height);
      context.fillStyle = getComputedStyle(canvas).color;
      levels.forEach((level, i) => {
        // Speech is quiet on a linear scale, so the square root makes it visible.
        const bar = Math.max(4, Math.min(1, Math.sqrt(level) * 1.8) * height);
        context.beginPath();
        context.roundRect(i * step + step * 0.2, (height - bar) / 2, step * 0.6, bar, step);
        context.fill();
      });
    };
    draw();
    if (!isActive) return;
    const timer = setInterval(draw, FRAME_MS);
    return () => clearInterval(timer);
  }, [getLevel, isActive]);

  return (
    <canvas
      ref={canvasRef}
      width={960}
      height={96}
      aria-hidden="true"
      className={`h-10 w-full ${isActive ? "text-accent" : "text-line"}`}
    />
  );
}
