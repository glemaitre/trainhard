export type ThemeToken = `--${string}`;

export function readThemeToken(token: ThemeToken): string {
  if (typeof document === "undefined") return "";
  return getComputedStyle(document.documentElement).getPropertyValue(token).trim();
}

export function readThemeNumber(token: ThemeToken): number {
  return Number(readThemeToken(token));
}
