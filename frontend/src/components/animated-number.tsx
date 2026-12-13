"use client";

// A number that counts up to its value (and glides to a new value when it changes).
// People who prefer reduced motion see the final number straight away.

import { useEffect, useRef, useState } from "react";

export type NumberFormat = "number" | "percent" | "hours";

export function formatNumber(value: number, format: NumberFormat) {
  if (format === "percent") return `${Math.round(value * 100)}%`;
  if (format === "hours") return `${Math.round(value * 10) / 10} h`;
  return Math.round(value).toLocaleString();
}

export function AnimatedNumber({ value, format = "number", duration = 750 }: {
  value: number;
  format?: NumberFormat;
  duration?: number;
}) {
  const [shown, setShown] = useState(0);
  const current = useRef(0);

  useEffect(() => {
    const from = current.current;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let frame = 0;
    const start = performance.now();
    const step = (now: number) => {
      const t = reduced ? 1 : Math.min((now - start) / duration, 1);
      const eased = 1 - (1 - t) ** 3;
      current.current = from + (value - from) * eased;
      setShown(current.current);
      if (t < 1) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [value, duration]);

  // Screen readers get the real value at once, not every step of the count.
  return (
    <>
      <span aria-hidden="true">{formatNumber(shown, format)}</span>
      <span className="sr-only">{formatNumber(value, format)}</span>
    </>
  );
}
