/** Screen-size modes and the on-screen keyboard: what the app's layout is built from. */
import { useEffect, useLayoutEffect, useState, type RefObject } from 'react';

/** Phones in portrait (and narrow windows): the graph on top, the cells below. */
export const STACKED = '(max-width: 699px) and (min-height: 500px)';
/** Phones in landscape and other short screens: side by side, with a slimmer top bar. */
export const SHORT = '(max-height: 499px)';
/** Touch screens: bigger targets, 16px inputs (smaller ones make iOS zoom in), a key bar. */
export const TOUCH = '(hover: none) and (pointer: coarse)';

export function useMedia(query: string): boolean {
  const [matches, setMatches] = useState(() => matchMedia(query).matches);
  useEffect(() => {
    const mq = matchMedia(query);
    const on = () => setMatches(mq.matches);
    on();
    mq.addEventListener('change', on);
    return () => mq.removeEventListener('change', on);
  }, [query]);
  return matches;
}

function useWindowWidth(): number {
  const [w, setW] = useState(() => window.innerWidth);
  useEffect(() => {
    const on = () => setW(window.innerWidth);
    window.addEventListener('resize', on);
    return () => window.removeEventListener('resize', on);
  }, []);
  return w;
}

export function useLayout() {
  return { stacked: useMedia(STACKED), short: useMedia(SHORT), touch: useMedia(TOUCH), width: useWindowWidth() };
}

/**
 * Keeps the app the size of the visible part of the page, so the on-screen keyboard never
 * covers it (iOS shrinks only the visual viewport). Pinch-zooming the page is left alone.
 */
export function watchViewport(): void {
  const vv = window.visualViewport;
  if (!vv) return;
  const root = document.documentElement;
  const update = () => {
    if (Math.abs(vv.scale - 1) > 0.01) return;
    root.style.setProperty('--app-h', `${Math.round(vv.height)}px`);
    root.style.setProperty('--app-top', `${Math.round(vv.offsetTop)}px`);
  };
  vv.addEventListener('resize', update);
  vv.addEventListener('scroll', update);
  update();
}

/** Opens a popover upwards when there isn't room for it below (a toolbar at the bottom of a phone). */
export function useFlip(open: boolean, pop: RefObject<HTMLElement | null>): void {
  useLayoutEffect(() => {
    const el = pop.current;
    if (!open || !el) return;
    el.classList.remove('up');
    if (el.getBoundingClientRect().bottom > window.innerHeight - 8) el.classList.add('up');
  }, [open, pop]);
}
