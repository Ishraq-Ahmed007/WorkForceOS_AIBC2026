export const THEME_STORAGE_KEY = "workforceos.theme";

export type Theme = "light" | "dark" | "system";

export function isTheme(value: string | null | undefined): value is Theme {
  return value === "light" || value === "dark" || value === "system";
}

// Runs before paint so the chosen theme is in effect while React hydrates.
export const themeBootstrap = `try {
  var theme = localStorage.getItem(${JSON.stringify(THEME_STORAGE_KEY)});
  if (theme === "light" || theme === "dark" || theme === "system") {
    document.documentElement.dataset.theme = theme;
  }
} catch {}`;
