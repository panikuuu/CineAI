import { useEffect, useMemo, useRef, useState } from "react";
import { changeEvening, emptyEvening, localDay, readEvening, type EveningChange, type EveningPlan } from "./evening-plan";

export function useEvening(username: string | null | undefined) {
  const key = `cineai.evening.${JSON.stringify(username ?? null)}`;
  const [day, setDay] = useState(localDay);
  const [recent, setRecent] = useState<{ key: string; plan: EveningPlan }>();
  const live = useRef(recent);
  const saved = useMemo(() => {
    try { return readEvening(window.localStorage.getItem(key), day); }
    catch { return emptyEvening(day); }
  }, [key, day]);
  const plan = recent?.key === key && recent.plan.day === day ? recent.plan : saved;

  useEffect(() => {
    let timer = 0;
    function refresh() {
      window.clearTimeout(timer);
      setDay(localDay());
      const midnight = new Date();
      midnight.setHours(24, 0, 0, 50);
      timer = window.setTimeout(refresh, midnight.getTime() - Date.now());
    }
    refresh();
    window.addEventListener("focus", refresh);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("focus", refresh);
    };
  }, []);

  function apply(action: EveningChange) {
    const today = localDay();
    const prior = live.current?.key === key ? live.current.plan : plan;
    const now = prior.day === today ? prior : emptyEvening(today);
    const next = changeEvening(now, action);
    if (next === now) return false;
    live.current = { key, plan: next };
    setRecent(live.current);
    setDay(today);
    try { window.localStorage.setItem(key, JSON.stringify(next)); } catch { /* Keep the plan available in this window. */ }
    return true;
  }

  return { plan, apply };
}
