"use client";

import { useSyncExternalStore } from "react";

import { Icon } from "@/components/icon";
import { isTheme, THEME_STORAGE_KEY, type Theme } from "@/lib/theme";

const themeEvent = "workforceos:theme";

function getTheme(): Theme {
  const theme = document.documentElement.dataset.theme;
  return isTheme(theme) ? theme : "system";
}

function getServerTheme(): Theme {
  return "system";
}

function subscribe(onChange: () => void) {
  function onStorage(event: StorageEvent) {
    if (event.key !== THEME_STORAGE_KEY && event.key !== null) return;
    document.documentElement.dataset.theme = isTheme(event.newValue) ? event.newValue : "system";
    onChange();
  }
  window.addEventListener(themeEvent, onChange);
  window.addEventListener("storage", onStorage);
  return () => {
    window.removeEventListener(themeEvent, onChange);
    window.removeEventListener("storage", onStorage);
  };
}

export function ThemeControl() {
  const theme = useSyncExternalStore(subscribe, getTheme, getServerTheme);
  return (
    <label className="shell-select theme-control">
      <Icon name={theme === "dark" ? "moon" : theme === "light" ? "sun" : "system"} size={16} />
      <select
        aria-label="Color theme"
        value={theme}
        onChange={(event) => {
          const value = event.currentTarget.value;
          if (!isTheme(value)) return;
          document.documentElement.dataset.theme = value;
          try {
            window.localStorage.setItem(THEME_STORAGE_KEY, value);
          } catch {
            // The selection is still applied when storage is unavailable.
          }
          window.dispatchEvent(new Event(themeEvent));
        }}
      >
        <option value="light">Light</option>
        <option value="dark">Dark</option>
        <option value="system">System</option>
      </select>
      <Icon name="chevron" size={13} />
    </label>
  );
}
