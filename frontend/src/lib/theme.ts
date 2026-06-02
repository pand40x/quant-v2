import { useSyncExternalStore } from "react";

export type Theme = "light" | "dark";

const STORAGE_KEY = "quant-theme";

/** Read the persisted theme, falling back to light (the default). */
function read(): Theme {
  if (typeof localStorage === "undefined") return "light";
  return localStorage.getItem(STORAGE_KEY) === "dark" ? "dark" : "light";
}

/** Apply the theme to <html> by toggling the `dark` class (Tailwind darkMode: 'class'). */
function apply(theme: Theme): void {
  const root = document.documentElement;
  root.classList.toggle("dark", theme === "dark");
}

/** Set the theme before first React paint to avoid a flash of the wrong theme.
 *  Called from main.tsx; index.html also does this inline as a belt-and-braces. */
export function initTheme(): void {
  apply(read());
}

const listeners = new Set<() => void>();

function subscribe(cb: () => void): () => void {
  listeners.add(cb);
  return () => listeners.delete(cb);
}

function emit(): void {
  for (const cb of listeners) cb();
}

export function setTheme(theme: Theme): void {
  if (typeof localStorage !== "undefined") localStorage.setItem(STORAGE_KEY, theme);
  apply(theme);
  emit();
}

export function toggleTheme(): void {
  setTheme(read() === "dark" ? "light" : "dark");
}

/** Reactive theme value. Re-renders subscribers when the theme changes. */
export function useTheme(): Theme {
  return useSyncExternalStore(subscribe, read, () => "light");
}
