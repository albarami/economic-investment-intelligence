// @vitest-environment jsdom
// R1-TOPBAR: the look's top bar in the mounted shell (S3-T15, DES-17).
import { readFileSync } from 'node:fs';
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { ScatterplotLayer } from '@deck.gl/layers';
import { MapLibreOverlay } from '@deck.gl/maplibre';
import { MountedPublicShell } from '../../src/app/MountedPublicShell';
import {
  motionPaused,
  ownAnimation,
  setMotionPaused,
} from '../../src/state/motion';
import { attachClock } from '../../src/stage/layers/overlay';

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  setMotionPaused(false);
  history.replaceState(null, '', '/');
  delete document.documentElement.dataset.theme;
  delete document.documentElement.dataset.motion;
});

function mount() {
  vi.stubGlobal('fetch', async () => ({ ok: false }));
  return render(<MountedPublicShell extractUrl={null} />);
}

function bar(container: HTMLElement): HTMLElement {
  return container.querySelector<HTMLElement>('[data-part="topbar"]')!;
}

it('switches theme in place, without navigation, and keeps it in the URL', () => {
  history.replaceState(null, '', '/?theme=dark');
  const view = mount();
  const before = location.pathname;
  expect(document.documentElement.dataset.theme).toBe('dark');
  const light = screen.getByRole('button', { name: 'Light' });
  expect(light.getAttribute('aria-pressed')).toBe('false');
  fireEvent.click(light);
  expect(document.documentElement.dataset.theme).toBe('light');
  expect(document.documentElement.dataset.themeChange).toBe('');
  expect(light.getAttribute('aria-pressed')).toBe('true');
  expect(location.pathname).toBe(before);
  expect(new URLSearchParams(location.search).get('theme')).toBe('light');
  expect(new URLSearchParams(location.search).get('lang')).toBe('en');
  expect(
    bar(view.container).querySelector('[data-control="theme-dark"]'),
  ).not.toBeNull();
});

it('pauses and resumes motion, stopping an owned running animation', () => {
  const animation = { pause: vi.fn(), resume: vi.fn() };
  const release = ownAnimation(animation);
  mount();
  const motion = screen.getByRole('button', { name: 'Pause motion' });
  expect(motion.getAttribute('aria-pressed')).toBe('false');
  fireEvent.click(motion);
  expect(motionPaused()).toBe(true);
  expect(animation.pause).toHaveBeenCalledTimes(1);
  expect(document.documentElement.dataset.motion).toBe('reduced');
  const resume = screen.getByRole('button', { name: 'Resume motion' });
  expect(resume.getAttribute('aria-pressed')).toBe('true');
  expect(resume.querySelector('[data-glyph="play"]')).not.toBeNull();
  fireEvent.click(resume);
  expect(animation.resume).toHaveBeenCalledTimes(1);
  expect(document.documentElement.dataset.motion).toBe('full');
  release();
});

it('starts paused when the system asks for reduced motion', () => {
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: query === '(prefers-reduced-motion: reduce)',
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  }));
  mount();
  expect(
    screen
      .getByRole('button', { name: 'Resume motion' })
      .getAttribute('aria-pressed'),
  ).toBe('true');
  expect(motionPaused()).toBe(true);
});

it('carries the language switch in the bar with its behaviour unchanged', () => {
  const view = mount();
  const language = bar(view.container).querySelector<HTMLButtonElement>(
    '[data-action="language"]',
  )!;
  expect(language.textContent).toBe('العربية');
  fireEvent.click(screen.getByRole('button', { name: 'Light' }));
  fireEvent.click(language);
  expect(document.documentElement.lang).toBe('ar');
  expect(new URLSearchParams(location.search).get('lang')).toBe('ar');
  expect(new URLSearchParams(location.search).get('theme')).toBe('light');
});

it('orders the bar from the inline start in Arabic, mirrored by direction', () => {
  history.replaceState(null, '', '/?lang=ar');
  const view = mount();
  const node = bar(view.container);
  expect(node.getAttribute('dir')).toBe('rtl');
  expect(
    [...node.querySelectorAll('[data-control]')].map((item) =>
      item.getAttribute('data-control'),
    ),
  ).toEqual(['theme-dark', 'theme-light', 'motion', 'language', 'reset']);
  expect(node.firstElementChild?.className).toBe('display-controls');
  expect(screen.getByRole('button', { name: 'داكن' })).not.toBeNull();
  expect(
    screen.getByRole('button', { name: 'إيقاف الحركة مؤقتًا' }),
  ).not.toBeNull();
});

it('pauses an animation registered while motion is already paused', () => {
  setMotionPaused(true);
  const animation = { pause: vi.fn(), resume: vi.fn() };
  const release = ownAnimation(animation);
  expect(animation.pause).toHaveBeenCalledTimes(1);
  release();
  setMotionPaused(false);
  expect(animation.resume).not.toHaveBeenCalled();
});

/** The shipped scene token, so the cross-fade has its documented length. */
function withTokens(): () => void {
  const sheet = document.createElement('style');
  sheet.textContent = readFileSync('src/styles/tokens.css', 'utf8');
  document.head.append(sheet);
  return () => sheet.remove();
}

for (const control of ['Light', 'العربية'] as const)
  it(`keeps path, other parameters, fragment and history state on the ${control} switch`, () => {
    history.replaceState(
      { kept: 'INVENTED' },
      '',
      '/INVENTED/path?keep=yes&lang=en&theme=dark#INVENTED-part',
    );
    mount();
    fireEvent.click(screen.getByRole('button', { name: control }));
    const address = new URL(location.href);
    expect(address.pathname).toBe('/INVENTED/path');
    expect(address.hash).toBe('#INVENTED-part');
    expect(address.searchParams.get('keep')).toBe('yes');
    expect(address.searchParams.get('lang')).toBe(
      control === 'Light' ? 'en' : 'ar',
    );
    expect(address.searchParams.get('theme')).toBe(
      control === 'Light' ? 'light' : 'dark',
    );
    expect([...address.searchParams.keys()].sort()).toEqual([
      'keep',
      'lang',
      'theme',
    ]);
    expect(history.state).toEqual({ kept: 'INVENTED' });
  });

it('a second theme switch owns the fade: the first one’s timer cannot end it early', () => {
  const untoken = withTokens();
  vi.useFakeTimers();
  mount();
  const root = document.documentElement;
  fireEvent.click(screen.getByRole('button', { name: 'Light' }));
  act(() => vi.advanceTimersByTime(600));
  fireEvent.click(screen.getByRole('button', { name: 'Dark' }));
  expect(vi.getTimerCount()).toBe(1);
  act(() => vi.advanceTimersByTime(600));
  expect(root.dataset.themeChange).toBe('');
  act(() => vi.advanceTimersByTime(200));
  expect(root.dataset.themeChange).toBeUndefined();
  untoken();
});

it('unmounting mid-fade cancels the timer and removes the fade mark', () => {
  const untoken = withTokens();
  vi.useFakeTimers();
  const view = mount();
  fireEvent.click(screen.getByRole('button', { name: 'Light' }));
  expect(document.documentElement.dataset.themeChange).toBe('');
  view.unmount();
  expect(document.documentElement.dataset.themeChange).toBeUndefined();
  expect(vi.getTimerCount()).toBe(0);
  untoken();
});

it('Pause motion ends a running night-layer fade and Resume restores it; removal releases the link', () => {
  const untoken = withTokens();
  const animation = { pause: vi.fn(), resume: vi.fn() };
  const releaseDouble = ownAnimation(animation);
  const night = new ScatterplotLayer({ id: 'night_lights:INVENTED', data: [] });
  const overlay = new MapLibreOverlay({ layers: [night] });
  vi.spyOn(overlay, 'onRemove').mockImplementation(() => undefined);
  const props = vi.spyOn(overlay, 'setProps');
  const clock = attachClock(overlay, [night]);
  const target = { setLight: vi.fn(), setSky: vi.fn() };
  // The night layer starts fading in with the scene duration.
  clock.applySun([0, 0, 1], target);
  const shown = () => props.mock.lastCall![0].layers![0]!;
  expect(shown().props.transitions).toEqual({ opacity: 800 });
  expect(shown().id).toBe('night_lights:INVENTED');
  mount();
  // Paused during that fade: a still layer lands at once, as reduced motion.
  fireEvent.click(screen.getByRole('button', { name: 'Pause motion' }));
  expect(animation.pause).toHaveBeenCalledTimes(1);
  expect(shown().props.transitions).toEqual({ opacity: 0 });
  expect(shown().id).toBe('night_lights:INVENTED:still');
  expect(shown().props.opacity).toBe(1);
  fireEvent.click(screen.getByRole('button', { name: 'Resume motion' }));
  expect(animation.resume).toHaveBeenCalledTimes(1);
  expect(shown().props.transitions).toEqual({ opacity: 800 });
  expect(shown().id).toBe('night_lights:INVENTED');
  clock.onRemove({} as Parameters<typeof clock.onRemove>[0]);
  const calls = props.mock.calls.length;
  fireEvent.click(screen.getByRole('button', { name: 'Pause motion' }));
  expect(props.mock.calls.length).toBe(calls);
  expect(animation.pause).toHaveBeenCalledTimes(2);
  releaseDouble();
  untoken();
});
