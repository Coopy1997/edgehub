import { useSyncExternalStore } from "react";

/**
 * Keeps the selected device in the URL, as in "/#cold-storage". Reloading, sharing the
 * link and the browser's back button then all work without a routing library.
 */
export function useSelectedDevice(): [string | null, (deviceId: string | null) => void] {
  const hash = useSyncExternalStore(
    (onChange) => {
      window.addEventListener("hashchange", onChange);
      return () => window.removeEventListener("hashchange", onChange);
    },
    () => window.location.hash.slice(1),
  );
  return [hash || null, (deviceId) => (window.location.hash = deviceId ?? "")];
}
