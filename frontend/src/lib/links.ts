/**
 * Only follow links that stay inside this app ("/projects/3"), never another
 * site ("https://…", "//evil.example") or a script ("javascript:…").
 * The API only sends internal paths; this is a second line of defence.
 */
export function internalHref(link: string | null | undefined): string | null {
  if (!link || !link.startsWith("/") || link.startsWith("//") || link.startsWith("/\\")) return null;
  return link;
}
