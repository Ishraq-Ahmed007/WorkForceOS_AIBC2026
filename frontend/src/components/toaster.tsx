"use client";

// Small notifications in the bottom-right corner after an action ("Task assigned to Rafi"),
// optionally with a button such as Undo. They close by themselves; hovering or focusing one
// pauses its timer (the thin bar at the bottom). Screen readers hear them through a live region.

import { createContext, useCallback, useContext, useMemo, useRef, useState } from "react";

import { AlertIcon, CheckCircleIcon, InfoIcon, SparkIcon, XIcon } from "@/components/icons";
import { cx } from "@/components/ui";

type ToastTone = "ok" | "bad" | "info" | "ai";

export interface ToastInput {
  title: string;
  description?: string;
  tone?: ToastTone;
  action?: { label: string; onClick: () => void | Promise<void> };
  /** Milliseconds before it closes by itself (default 5 s, 9 s when it has an action). */
  duration?: number;
}

interface ToastItem extends ToastInput {
  id: number;
  leaving: boolean;
}

const TONES: Record<ToastTone, { icon: (p: { className?: string }) => React.ReactNode; color: string; bar: string }> = {
  ok: { icon: CheckCircleIcon, color: "text-ok", bar: "bg-ok" },
  bad: { icon: AlertIcon, color: "text-bad", bar: "bg-bad" },
  info: { icon: InfoIcon, color: "text-info", bar: "bg-info" },
  ai: { icon: SparkIcon, color: "text-ai", bar: "bg-ai" },
};

const ToastContext = createContext<(toast: ToastInput) => void>(() => {});

/** toast({ title, description?, tone?, action? }) */
export function useToast() {
  return useContext(ToastContext);
}

export function Toaster({ children }: { children: React.ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const seq = useRef(0);

  const dismiss = useCallback((id: number) => {
    setItems((list) => list.map((t) => (t.id === id ? { ...t, leaving: true } : t)));
    window.setTimeout(() => setItems((list) => list.filter((t) => t.id !== id)), 200);
  }, []);

  const toast = useCallback((input: ToastInput) => {
    seq.current += 1;
    const item: ToastItem = { ...input, id: seq.current, leaving: false };
    setItems((list) => [...list.filter((t) => !t.leaving).slice(-3), item]);
  }, []);

  const value = useMemo(() => toast, [toast]);

  return (
    <ToastContext.Provider value={value}>
      {children}
      <section
        aria-label="Notifications"
        aria-live="polite"
        className="pointer-events-none fixed inset-x-4 bottom-4 z-[70] flex flex-col items-end gap-2 sm:left-auto sm:w-[380px]"
      >
        {items.map((t) => (
          <ToastView key={t.id} toast={t} onDismiss={() => dismiss(t.id)} />
        ))}
      </section>
    </ToastContext.Provider>
  );
}

function ToastView({ toast: t, onDismiss }: { toast: ToastItem; onDismiss: () => void }) {
  const tone = TONES[t.tone ?? "ok"];
  const Icon = tone.icon;
  const duration = t.duration ?? (t.action ? 9000 : 5000);
  return (
    <div
      data-leaving={t.leaving}
      className="aa-toast pointer-events-auto relative w-full overflow-hidden rounded-xl border border-line bg-surface shadow-pop"
    >
      <div className="flex items-start gap-3 py-3 pl-3.5 pr-2.5">
        <Icon className={cx("mt-0.5 h-4.5 w-4.5 shrink-0", tone.color)} />
        <div className="min-w-0 flex-1">
          <p className="text-sm font-medium text-fg">{t.title}</p>
          {t.description && <p className="mt-0.5 text-xs leading-relaxed text-fg-3">{t.description}</p>}
        </div>
        {t.action && (
          <button
            type="button"
            onClick={() => {
              void t.action!.onClick();
              onDismiss();
            }}
            className="shrink-0 rounded-md px-2 py-1 text-xs font-semibold text-brand-ink transition-colors hover:bg-brand-soft focus-visible:outline-2 focus-visible:outline-brand"
          >
            {t.action.label}
          </button>
        )}
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Dismiss notification"
          className="shrink-0 rounded-md p-1 text-fg-3 transition-colors hover:bg-surface-3 hover:text-fg focus-visible:outline-2 focus-visible:outline-brand"
        >
          <XIcon className="h-3.5 w-3.5" />
        </button>
      </div>
      {/* The timer: when this bar has shrunk away, the notification closes. Hover pauses it (globals.css). */}
      <div
        className={cx("aa-toast-timer absolute inset-x-0 bottom-0 h-0.5 opacity-60", tone.bar)}
        style={{ animationDuration: `${duration}ms` }}
        onAnimationEnd={() => {
          if (!t.leaving) onDismiss();
        }}
      />
    </div>
  );
}
