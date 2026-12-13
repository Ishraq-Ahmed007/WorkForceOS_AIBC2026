"use client";

// The animated card in the hero: a client message arrives, its promises are picked
// out (PromiseDesk, coming soon), and the best free person is suggested for the
// work (work matching, available today). It loops; with reduced motion it shows
// the finished state and stays still.

import { useEffect, useState } from "react";

import { cx } from "@/components/ui";

import { CheckIcon } from "./icons";

const MESSAGE = "Hi! Can you send the training video by Thursday? And please keep the product demo on Friday as planned.";
const PHRASES = ["training video by Thursday", "product demo on Friday"];
const COMMITMENTS = [
  { title: "Training video", kind: "Delivery", due: "Due Thursday" },
  { title: "Product demo", kind: "Meeting", due: "Friday, as planned" },
];
const CANDIDATES = [
  { name: "Rafi Ahmed", initials: "RA", detail: "Video editing 5/5 · 60% booked", score: 0.92, tone: "from-indigo-400 to-cyan-300" },
  { name: "Tania Islam", initials: "TI", detail: "Video editing 4/5 · 85% booked", score: 0.78, tone: "from-violet-400 to-indigo-300" },
  { name: "Sabbir Hasan", initials: "SH", detail: "Motion graphics 3/5 · on leave Thursday", score: 0.41, tone: "from-slate-400 to-slate-300" },
];

// Steps of one loop
const TYPING = 0, HIGHLIGHT = 1, COMMITTED = 2, MATCHED = 3, ACCEPTED = 4;
const START_MS = 500;
const CHAR_MS = 26;
const TYPED_MS = START_MS + MESSAGE.length * CHAR_MS;
const SCHEDULE: [number, number][] = [
  [HIGHLIGHT, TYPED_MS + 350],
  [COMMITTED, TYPED_MS + 1100],
  [MATCHED, TYPED_MS + 2300],
  [ACCEPTED, TYPED_MS + 3900],
];
const LOOP_MS = TYPED_MS + 8000;

/** The message split into plain and highlighted parts, with their positions in MESSAGE. */
const SEGMENTS = (() => {
  const out: { text: string; start: number; mark: boolean }[] = [];
  let pos = 0;
  for (const phrase of PHRASES) {
    const at = MESSAGE.indexOf(phrase, pos);
    if (at > pos) out.push({ text: MESSAGE.slice(pos, at), start: pos, mark: false });
    out.push({ text: phrase, start: at, mark: true });
    pos = at + phrase.length;
  }
  if (pos < MESSAGE.length) out.push({ text: MESSAGE.slice(pos), start: pos, mark: false });
  return out;
})();

function useStory() {
  const [chars, setChars] = useState(0);
  const [step, setStep] = useState(TYPING);

  useEffect(() => {
    const timers: number[] = [];
    let typing: number | undefined;
    const at = (ms: number, fn: () => void) => { timers.push(window.setTimeout(fn, ms)); };

    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      at(0, () => { setChars(MESSAGE.length); setStep(ACCEPTED); });
      return () => timers.forEach(clearTimeout);
    }

    const run = () => {
      timers.length = 0;
      at(0, () => { setStep(TYPING); setChars(0); });
      at(START_MS, () => {
        typing = window.setInterval(() => {
          setChars((c) => {
            if (c + 1 >= MESSAGE.length) window.clearInterval(typing);
            return Math.min(c + 1, MESSAGE.length);
          });
        }, CHAR_MS);
      });
      for (const [s, ms] of SCHEDULE) at(ms, () => setStep(s));
      at(LOOP_MS, run);
    };
    run();
    return () => {
      timers.forEach(clearTimeout);
      window.clearInterval(typing);
    };
  }, []);

  return { chars, step };
}

function Label({ children, status }: { children: React.ReactNode; status: "soon" | "live" }) {
  return (
    <div className="mb-2.5 flex items-center justify-between gap-3">
      <p className="text-[10.5px] font-semibold uppercase tracking-[0.14em] text-slate-400">{children}</p>
      <span className={cx(
        "rounded-full px-2 py-0.5 text-[10px] font-medium ring-1",
        status === "live" ? "bg-emerald-400/10 text-emerald-300 ring-emerald-400/30" : "bg-amber-400/10 text-amber-200 ring-amber-300/30",
      )}>
        {status === "live" ? "Live today" : "Coming soon"}
      </span>
    </div>
  );
}

export function StoryDemo() {
  const { chars, step } = useStory();
  const typingDone = chars >= MESSAGE.length;

  return (
    <div className="relative">
      <p className="sr-only">
        Example: a client asks for the training video by Thursday and the product demo on Friday. Both promises are
        picked out, Rafi Ahmed is suggested as the best fit to edit the video, and Rafi accepts the task.
      </p>
      <div className="absolute -inset-px rounded-[28px] bg-gradient-to-br from-indigo-400/40 via-violet-400/10 to-cyan-300/40 opacity-70 blur-[1px]" aria-hidden="true" />
      <div aria-hidden="true" className="relative overflow-hidden rounded-[27px] border border-white/10 bg-slate-900/80 shadow-2xl shadow-indigo-950/60 backdrop-blur-xl">
        {/* window bar */}
        <div className="flex items-center gap-2 border-b border-white/10 px-5 py-3">
          <span className="h-2.5 w-2.5 rounded-full bg-rose-400/70" />
          <span className="h-2.5 w-2.5 rounded-full bg-amber-300/70" />
          <span className="h-2.5 w-2.5 rounded-full bg-emerald-400/70" />
          <p className="ml-3 truncate text-xs text-slate-400">Brightline Foods · client messages</p>
        </div>

        <div className="space-y-5 p-5 sm:p-6">
          {/* the message */}
          <div className="flex gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-amber-300 to-rose-400 text-xs font-bold text-slate-950">NK</div>
            <div className="min-w-0 flex-1">
              <p className="text-xs text-slate-400"><span className="font-medium text-slate-200">Nusrat Karim</span> · client · 10:42</p>
              <p className="mt-1.5 min-h-[4.5rem] rounded-2xl rounded-tl-sm bg-white/[0.06] px-3.5 py-2.5 text-[13.5px] leading-relaxed text-slate-100">
                <span>
                  {SEGMENTS.map((seg) => {
                    const shown = seg.text.slice(0, Math.max(0, chars - seg.start));
                    if (!shown) return null;
                    return seg.mark ? (
                      <mark key={seg.start} className={cx(
                        "-mx-0.5 rounded-md bg-transparent px-0.5 text-inherit transition-all duration-500",
                        step >= HIGHLIGHT && "bg-indigo-400/25 text-indigo-100 shadow-[0_0_0_1px_rgb(129_140_248/0.45)]",
                      )}>{shown}</mark>
                    ) : <span key={seg.start}>{shown}</span>;
                  })}
                  {!typingDone && <span className="ml-0.5 inline-block h-4 w-[2px] translate-y-0.5 animate-pulse bg-indigo-300" />}
                </span>
              </p>
            </div>
          </div>

          {/* commitments */}
          <div>
            <Label status="soon">Promises found · PromiseDesk</Label>
            <div className="grid gap-2 sm:grid-cols-2">
              {COMMITMENTS.map((c, i) => (
                <div key={c.title} style={{ transitionDelay: `${i * 160}ms` }} className={cx(
                  "flex items-center gap-3 rounded-xl border border-white/10 bg-white/[0.04] px-3 py-2.5 transition-all duration-500",
                  step >= COMMITTED ? "translate-y-0 opacity-100" : "translate-y-2 opacity-0",
                )}>
                  <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-indigo-400/15 text-indigo-200">
                    <CheckIcon className="h-4 w-4" />
                  </span>
                  <div className="min-w-0">
                    <p className="truncate text-[13px] font-medium text-white">{c.title}</p>
                    <p className="truncate text-[11.5px] text-slate-400">{c.kind} · {c.due}</p>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* matching */}
          <div>
            <Label status="live">Who should edit the video? · Work matching</Label>
            <div className="space-y-2">
              {CANDIDATES.map((p, i) => (
                <div key={p.name} style={{ transitionDelay: `${i * 120}ms` }} className={cx(
                  "flex items-center gap-3 rounded-xl px-3 py-2 transition-all duration-500",
                  step >= MATCHED ? "translate-x-0 opacity-100" : "-translate-x-2 opacity-0",
                  i === 0 && step >= MATCHED && "bg-white/[0.05] ring-1 ring-indigo-300/30",
                )}>
                  <span className={cx("flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br text-[11px] font-bold text-slate-950", p.tone)}>{p.initials}</span>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-2">
                      <p className="truncate text-[13px] font-medium text-white">
                        {p.name}{i === 0 && <span className="ml-2 rounded-full bg-indigo-400/20 px-1.5 py-0.5 text-[10px] font-semibold text-indigo-200">Best fit</span>}
                      </p>
                      <p className="text-xs tabular-nums text-slate-300">{p.score.toFixed(2)}</p>
                    </div>
                    <p className="truncate text-[11.5px] text-slate-400">{p.detail}</p>
                    <div className="mt-1.5 h-1 overflow-hidden rounded-full bg-white/10">
                      <div
                        className={cx("h-full rounded-full bg-gradient-to-r transition-[width] duration-1000 ease-out", p.tone)}
                        style={{ width: step >= MATCHED ? `${p.score * 100}%` : "0%", transitionDelay: `${250 + i * 120}ms` }}
                      />
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* accepted */}
          <div className={cx(
            "flex items-center gap-3 rounded-xl border border-emerald-400/25 bg-emerald-400/10 px-3.5 py-2.5 transition-all duration-500",
            step >= ACCEPTED ? "scale-100 opacity-100" : "scale-95 opacity-0",
          )}>
            <span className="relative flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-emerald-400 text-slate-950">
              {step >= ACCEPTED && <span className="aa-ping absolute inset-0 rounded-full bg-emerald-400" aria-hidden="true" />}
              <CheckIcon className="relative h-3.5 w-3.5" />
            </span>
            <p className="text-[13px] text-emerald-100">
              <span className="font-semibold">Rafi accepted the task.</span> A specialist reviews it before it goes to the client.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
