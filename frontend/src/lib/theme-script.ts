// Shared by the server layout (app/layout.tsx) and the theme hook (lib/theme.ts), so it lives in a plain module.

export const THEME_KEY = "aa-theme";

/** Runs in <head> before the page paints, so a dark page never flashes white. Keep it tiny and self-contained. */
export const THEME_SCRIPT = `(function(){try{var t=localStorage.getItem("${THEME_KEY}");var d=t==="dark"||(t!=="light"&&matchMedia("(prefers-color-scheme: dark)").matches);var e=document.documentElement;e.classList.toggle("dark",d);e.style.colorScheme=d?"dark":"light"}catch(_){}})()`;
