import { useSyncExternalStore } from "react";

const query = () => window.matchMedia("(prefers-color-scheme: dark)");

function subscribe(changed: () => void): () => void {
  const watch = new MutationObserver(changed);
  watch.observe(document.documentElement, { attributeFilter: ["data-theme"] });
  const system = query();
  system.addEventListener("change", changed);
  return () => {
    watch.disconnect();
    system.removeEventListener("change", changed);
  };
}

const isDark = () => {
  const chosen = document.documentElement.dataset.theme;
  return chosen ? chosen === "dark" : query().matches;
};

export const useDark = () => useSyncExternalStore(subscribe, isDark, () => false);

const slim = () => window.matchMedia("(max-width: 500px)");
const watchSlim = (changed: () => void) => {
  const screen = slim();
  screen.addEventListener("change", changed);
  return () => screen.removeEventListener("change", changed);
};
/** A phone held upright. */
export const useSlim = () => useSyncExternalStore(watchSlim, () => slim().matches, () => false);

/** Switches the theme. If the new one is what the system uses, the page follows the system again. */
export function toggleTheme(): void {
  const next = isDark() ? "light" : "dark";
  const root = document.documentElement;
  const follow = next === (query().matches ? "dark" : "light");
  if (follow) delete root.dataset.theme;
  else root.dataset.theme = next;
  try {
    if (follow) localStorage.removeItem("theme");
    else localStorage.setItem("theme", next);
  } catch { /* private window: the choice lasts until the page is closed */ }
}
