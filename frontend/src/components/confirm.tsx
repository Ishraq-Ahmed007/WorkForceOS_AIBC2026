"use client";

// A styled "Are you sure?" dialog for actions that are hard to undo, instead of window.confirm.
//   const confirm = useConfirm();
//   if (await confirm({ title: "Remove Rafi?", body: "…", confirmLabel: "Remove" })) { … }
// It is a native modal <dialog>: focus stays inside, Esc cancels, the safe choice has focus first.

import { createContext, useCallback, useContext, useRef, useState } from "react";

import { AlertIcon } from "@/components/icons";
import { Button } from "@/components/ui";

interface ConfirmOptions {
  title: string;
  body?: React.ReactNode;
  confirmLabel?: string;
  /** "danger" for destructive actions (red button). */
  tone?: "danger" | "primary";
}

const ConfirmContext = createContext<(options: ConfirmOptions) => Promise<boolean>>(async () => false);

export function useConfirm() {
  return useContext(ConfirmContext);
}

export function ConfirmProvider({ children }: { children: React.ReactNode }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const resolver = useRef<((ok: boolean) => void) | null>(null);
  const [options, setOptions] = useState<ConfirmOptions | null>(null);

  const confirm = useCallback((next: ConfirmOptions) => {
    resolver.current?.(false); // a previous question left open counts as "no"
    setOptions(next);
    dialog.current?.showModal();
    return new Promise<boolean>((resolve) => {
      resolver.current = resolve;
    });
  }, []);

  const finish = (ok: boolean) => {
    resolver.current?.(ok);
    resolver.current = null;
    dialog.current?.close();
  };

  return (
    <ConfirmContext.Provider value={confirm}>
      {children}
      <dialog
        ref={dialog}
        aria-labelledby="confirm-title"
        onClose={() => {
          resolver.current?.(false);
          resolver.current = null;
        }}
        onClick={(e) => {
          if (e.target === dialog.current) finish(false);
        }}
        className="aa-dialog m-auto w-[min(440px,calc(100vw-2rem))] max-w-none rounded-2xl border border-line bg-surface p-0 text-fg shadow-pop"
      >
        {options && (
          <div className="p-6">
            <div className="flex gap-3.5">
              {options.tone !== "primary" && (
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-bad-soft text-bad-ink">
                  <AlertIcon className="h-5 w-5" />
                </span>
              )}
              <div className="min-w-0">
                <h2 id="confirm-title" className="text-base font-semibold text-fg">{options.title}</h2>
                {options.body && <div className="mt-1.5 text-sm leading-relaxed text-fg-3">{options.body}</div>}
              </div>
            </div>
            <div className="mt-6 flex justify-end gap-2">
              <Button variant="secondary" autoFocus onClick={() => finish(false)}>Cancel</Button>
              <Button variant={options.tone === "primary" ? "primary" : "destructive"} onClick={() => finish(true)}>
                {options.confirmLabel ?? "Confirm"}
              </Button>
            </div>
          </div>
        )}
      </dialog>
    </ConfirmContext.Provider>
  );
}
