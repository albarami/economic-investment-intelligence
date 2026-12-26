// @vitest-environment jsdom
import { cleanup, fireEvent, render, act } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { App } from '../../src/app/App';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  history.replaceState(null, '', '/');
});

async function atlas() {
  vi.stubGlobal('fetch', async () => new Response(null, { status: 404 }));
  const { container } = render(<App />);
  await act(async () => {});
  return (selector: string) => container.querySelector<HTMLElement>(selector);
}

it('opens the site journey from Explore without picking a place or a size', async () => {
  const get = await atlas();
  expect(get('.atlas-brand')?.textContent ?? '').toContain('Qatar Atlas');
  fireEvent.click(get('[data-topics]')!);
  expect(get('[data-atlas-site]')).not.toBeNull();
  fireEvent.click(get('[data-atlas-site]')!);
  expect(document.activeElement).toBe(get('[data-picker="place"] input'));
  expect(get('[data-part="place-selected"]')).toBeNull();
  expect(get('[data-part="outline"]')).toBeNull();
});
it('keeps Explore and the draft on the language switch and returns to its trigger', async () => {
  const get = await atlas();
  fireEvent.change(get('input')!, { target: { value: 'INVENTED' } });
  fireEvent.click(get('[data-topics]')!);
  fireEvent.click(get('[data-control="language"]')!);
  expect(get('.atlas-brand')?.textContent ?? '').toContain('أطلس قطر');
  expect(get('[data-atlas-site]')?.textContent).toBe('اختيار الموقع');
  fireEvent.keyDown(document, { key: 'Escape' });
  expect(document.activeElement).toBe(get('[data-topics]'));
  expect(get('input')).toHaveProperty('value', 'INVENTED');
});

it('offers shop, hotel and factory first and never prints origin labels', async () => {
  const get = await atlas();
  fireEvent.click(get('[data-topics]')!);
  expect(get('.opening-topics')?.textContent).not.toMatch(/\bpublic\b/i);
  expect(
    [...document.querySelectorAll('[data-group]')]
      .slice(0, 3)
      .map((el) => el.getAttribute('data-group')),
  ).toEqual(['opening.shop', 'opening.hotels', 'opening.factory']);
});
