"use client";

import { useEffect, useRef, useState } from "react";

const SHOW_AFTER_MS = 150;
const KEEP_AT_LEAST_MS = 300;

/**
 * Loads data with a quiet skeleton: the skeleton appears only if loading
 * takes longer than 150 ms, and once shown it stays for at least 300 ms.
 * Returns { data, error, phase } where phase is "wait" (reserve the layout,
 * show nothing), "skeleton" or "ready".
 */
export function useLoad(loader, deps = []) {
  const [state, setState] = useState({ data: null, error: null, phase: "wait" });
  const shownAt = useRef(null);

  useEffect(() => {
    let cancelled = false;
    shownAt.current = null;
    const timer = setTimeout(() => {
      if (cancelled) return;
      shownAt.current = Date.now();
      setState((s) => (s.phase === "ready" ? s : { ...s, phase: "skeleton" }));
    }, SHOW_AFTER_MS);

    const finish = (next) => {
      clearTimeout(timer);
      const wait = shownAt.current === null ? 0 : Math.max(0, KEEP_AT_LEAST_MS - (Date.now() - shownAt.current));
      setTimeout(() => { if (!cancelled) setState({ ...next, phase: "ready" }); }, wait);
    };

    loader().then((data) => finish({ data, error: null }), (error) => finish({ data: null, error }));
    return () => { cancelled = true; clearTimeout(timer); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  return state;
}

/** True when the visitor asks for reduced motion. */
export function useReducedMotion() {
  const [reduced, setReduced] = useState(false);
  useEffect(() => {
    const query = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setReduced(query.matches);
    update();
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  return reduced;
}

/** Charts animate once, on first render, and not at all with reduced motion. */
export function useAnimateOnce() {
  const reduced = useReducedMotion();
  const [first, setFirst] = useState(true);
  useEffect(() => {
    const timer = setTimeout(() => setFirst(false), 400);
    return () => clearTimeout(timer);
  }, []);
  return first && !reduced;
}
