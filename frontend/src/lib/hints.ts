// Remembers a few names the browser has already shown, so a page can draw its title in the very
// first frame (before its data arrives). That lets a project's name glide from the list into the
// project page's header (a shared view transition needs both ends on screen at once).

const names = new Map<string, string>();

export function rememberName(key: string, name: string) {
  names.set(key, name);
}

export function knownName(key: string): string | undefined {
  return names.get(key);
}
