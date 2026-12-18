import { useSyncExternalStore } from "react";

/** Subscribes to a CSS media query, e.g. useMedia("(max-width: 899px)"). */
export function useMedia(query: string): boolean {
  return useSyncExternalStore(
    (notify) => {
      const mql = window.matchMedia(query);
      mql.addEventListener("change", notify);
      return () => mql.removeEventListener("change", notify);
    },
    () => window.matchMedia(query).matches,
    () => false,
  );
}
