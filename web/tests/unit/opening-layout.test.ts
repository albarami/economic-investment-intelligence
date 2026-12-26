// @vitest-environment jsdom
import { createElement } from 'react';
import { cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { MountedPublicShell } from '../../src/app/MountedPublicShell';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  history.replaceState(null, '', '/');
});

function opening() {
  vi.stubGlobal('fetch', async () => ({ ok: false }));
  const { container } = render(
    createElement(MountedPublicShell, { extractUrl: null }),
  );
  const element = (selector: string) =>
    container.querySelector<HTMLElement>(selector)!;
  return {
    get toggle() {
      return element('.sheet-toggle');
    },
    start() {
      const example = element('[data-question="electricity_growth"]');
      expect(example).not.toBeNull();
      fireEvent.click(example);
    },
    bar: element('.topbar'),
    reset: element('[data-control="reset"]'),

    brief: element('.brief-column'),
  };
}

it('keeps the header outside both the sheet and its scroll port', () => {
  const { bar, reset } = opening();
  expect(Boolean(bar.closest('.answer-sheet, .brief-column'))).toBe(false);
  expect(bar.lastElementChild).toBe(reset);
});

it('names the mounted scroll port as the target of the sheet control', () => {
  const view = opening();
  expect(view.toggle).toBeNull();
  view.start();
  const { toggle, brief } = view;
  const target = document.getElementById(toggle.getAttribute('aria-controls')!);
  expect(target === brief).toBe(true);
});

it('restores the collapsed sheet in the same action as Reset', () => {
  const view = opening();
  view.start();
  const { toggle, reset } = view;
  fireEvent.click(toggle);
  expect(toggle.getAttribute('aria-expanded')).toBe('true');
  fireEvent.click(reset);
  expect(view.toggle).toBeNull();
  view.start();
  expect(view.toggle.getAttribute('aria-expanded')).toBe('false');
});
