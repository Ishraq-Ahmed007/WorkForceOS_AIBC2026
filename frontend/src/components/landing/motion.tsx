"use client";

// Motion helpers for the landing page. The CSS lives in app/globals.css (".reveal", ".aa-spotlight")
// and turns itself off for people who prefer reduced motion.

import { useEffect, useRef, useState } from "react";

import { cx } from "@/components/ui";

/** Slides its content in the first time it scrolls into view. */
export function Reveal({ children, className, delay = 0 }: { children: React.ReactNode; className?: string; delay?: number }) {
  const ref = useRef<HTMLDivElement>(null);
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const observer = new IntersectionObserver(([entry]) => {
      if (entry?.isIntersecting) {
        setVisible(true);
        observer.disconnect();
      }
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.12 });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  return (
    <div ref={ref} data-visible={visible} style={{ transitionDelay: `${delay}ms` }} className={cx("reveal", className)}>
      {children}
    </div>
  );
}

/** A card with a soft glow that follows the pointer. */
export function SpotlightCard({ children, className }: { children: React.ReactNode; className?: string }) {
  const onPointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    e.currentTarget.style.setProperty("--x", `${e.clientX - box.left}px`);
    e.currentTarget.style.setProperty("--y", `${e.clientY - box.top}px`);
  };
  return (
    <div
      onPointerMove={onPointerMove}
      className={cx(
        "aa-spotlight relative h-full overflow-hidden rounded-2xl border border-white/10 bg-white/[0.03] p-6",
        "transition duration-300 hover:-translate-y-1 hover:border-white/20 hover:bg-white/[0.05] motion-reduce:hover:translate-y-0",
        className,
      )}
    >
      {children}
    </div>
  );
}
