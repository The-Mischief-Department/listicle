import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import type { Me } from "./api";

export const MeContext = createContext<Me | null>(null);

export function useMe() {
  return useContext(MeContext);
}

/** First name for an email, from the users list. */
export function useWho() {
  const me = useMe();
  return (email: string) => {
    if (!email) return "";
    if (me && email === me.email) return "you";
    const u = me?.users.find((x) => x.email === email);
    return u?.display_name || email.split("@")[0];
  };
}

/** Load data, with reload() and optional polling while the tab is visible. */
export function useLoad<T>(fn: () => Promise<T>, deps: unknown[], pollMs = 0) {
  const [data, setData] = useState<T | undefined>(undefined);
  const [error, setError] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const fnRef = useRef(fn);
  fnRef.current = fn;
  const reload = useCallback(async () => {
    try {
      const d = await fnRef.current();
      setData(d);
      setError("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => {
    setLoading(true);
    reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(() => {
    if (!pollMs) return;
    const t = setInterval(() => document.visibilityState === "visible" && reload(), pollMs);
    const onVis = () => document.visibilityState === "visible" && reload();
    document.addEventListener("visibilitychange", onVis);
    return () => {
      clearInterval(t);
      document.removeEventListener("visibilitychange", onVis);
    };
  }, [pollMs, reload]);
  return { data, setData, error, loading, reload };
}
