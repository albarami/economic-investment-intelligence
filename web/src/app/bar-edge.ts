/**
 * The lower edge of the mounted page's top bar, measured in one place and
 * given to the stylesheet as one property of the page: the source drawer of
 * the opening starts below it (answer.css). While the bar has no box to
 * measure the property is absent, and the stylesheet's own sum stands.
 */
import { useLayoutEffect, type RefObject } from 'react';

export const BAR_EDGE = '--eii-bar-edge';

/**
 * Keeps the property on `page` for as long as the page is mounted: measured
 * for a new scene or language, when the bar changes its size and when the
 * window does. The observer, the listener and the property go with the page.
 */
export function useBarEdge(
  page: RefObject<HTMLElement | null>,
  holder: HTMLElement | null,
  scene: string,
  language: string,
): void {
  useLayoutEffect(() => {
    const root = page.current;
    const bar = holder?.querySelector('[data-part="topbar"]');
    if (!root || !bar) return;
    const measure = () => {
      const { bottom, height } = bar.getBoundingClientRect();
      if (height > 0) root.style.setProperty(BAR_EDGE, `${bottom}px`);
      else root.style.removeProperty(BAR_EDGE);
    };
    measure();
    const observer =
      typeof ResizeObserver === 'undefined'
        ? null
        : new ResizeObserver(measure);
    observer?.observe(bar);
    window.addEventListener('resize', measure);
    return () => {
      observer?.disconnect();
      window.removeEventListener('resize', measure);
      root.style.removeProperty(BAR_EDGE);
    };
  }, [page, holder, scene, language]);
}
