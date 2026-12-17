import { useCallback, useEffect, useState } from "react";

// Remembers the last answer for each key, so going back to a device is instant
// while fresh data loads behind it.
const cache = new Map<string, unknown>();

interface Polling<T> {
  data: T | undefined;
  error: string | null;
  refresh: () => Promise<void>;
}

/**
 * Loads data now and again every `intervalMs`.
 *
 * Polling is the simplest way to stay up to date: no open connections to manage, and
 * it recovers from any outage by itself. WebSockets would be worth it with hundreds
 * of viewers, or if updates had to arrive in under a second.
 */
export function usePolling<T>(key: string, load: () => Promise<T>, intervalMs: number): Polling<T> {
  const [, redraw] = useState(0);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      cache.set(key, await load());
      setError(null);
    } catch (problem) {
      // Old data stays on screen. It is more useful than an empty page.
      setError(problem instanceof Error ? problem.message : "Something went wrong.");
    }
    redraw((count) => count + 1);
    // `key` identifies what `load` fetches, so it is the only dependency needed.
  }, [key]);

  useEffect(() => {
    let timer: number | undefined;
    let stopped = false;

    async function tick() {
      // No need to poll while nobody is looking at the tab.
      if (!document.hidden) await refresh();
      // Waiting for the answer first means slow requests can never pile up.
      if (!stopped) timer = window.setTimeout(tick, intervalMs);
    }
    function onVisible() {
      if (!document.hidden) void refresh();
    }

    void tick();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      stopped = true;
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [refresh, intervalMs]);

  return { data: cache.get(key) as T | undefined, error, refresh };
}
