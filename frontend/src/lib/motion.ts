"use client";

import { useSyncExternalStore } from "react";

const storageKey = "workforceos.motion";
const motionEvent = "workforceos:motion";
const reducedMotion = "(prefers-reduced-motion: reduce)";

function getMode() {
  if (window.matchMedia(reducedMotion).matches) return "reduced";
  return document.documentElement.dataset.motion === "paused" ? "paused" : "full";
}

function subscribe(notify: () => void) {
  const media = window.matchMedia(reducedMotion);
  function storageChanged(event: StorageEvent) {
    if (event.key !== storageKey && event.key !== null) return;
    document.documentElement.dataset.motion = event.newValue === "paused" ? "paused" : "full";
    notify();
  }
  window.addEventListener(motionEvent, notify);
  window.addEventListener("storage", storageChanged);
  media.addEventListener("change", notify);
  return () => {
    window.removeEventListener(motionEvent, notify);
    window.removeEventListener("storage", storageChanged);
    media.removeEventListener("change", notify);
  };
}

export function useMotionMode() {
  return useSyncExternalStore(subscribe, getMode, () => "reduced" as const);
}

export function setMotionPaused(paused: boolean) {
  const mode = paused ? "paused" : "full";
  document.documentElement.dataset.motion = mode;
  try {
    window.localStorage.setItem(storageKey, mode);
  } catch {
    // Apply the preference to this tab even when storage is unavailable.
  }
  window.dispatchEvent(new Event(motionEvent));
}
