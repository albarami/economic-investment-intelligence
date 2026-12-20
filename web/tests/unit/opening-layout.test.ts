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
    bar: element('.topbar'),
    reset: element('[data-control="reset"]'),
    toggle: element('.sheet-toggle'),
    brief: element('.brief-column'),
  };
}

it('keeps the header outside both the sheet and its scroll port', () => {
  const { bar, reset } = opening();
  expect(Boolean(bar.closest('.answer-sheet, .brief-column'))).toBe(false);
  expect(bar.lastElementChild).toBe(reset);
});

it('names the mounted scroll port as the target of the sheet control', () => {
  const { toggle, brief } = opening();
  const target = document.getElementById(toggle.getAttribute('aria-controls')!);
  expect(target === brief).toBe(true);
});

it('restores the collapsed sheet in the same action as Reset', () => {
  const { toggle, reset } = opening();
  fireEvent.click(toggle);
  expect(toggle.getAttribute('aria-expanded')).toBe('true');
  fireEvent.click(reset);
  expect(toggle.getAttribute('aria-expanded')).toBe('false');
});
