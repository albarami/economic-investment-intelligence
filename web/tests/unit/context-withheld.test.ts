// @vitest-environment jsdom
import { cleanup, fireEvent, within } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { text } from '../../src/i18n';
import { exposedCounts } from '../fixtures/audience-origin';
import { contextInput, contextPayloads } from '../fixtures/public-context';
import { card } from './context-card';

afterEach(cleanup);

it('F07 explains only withheld results and restores focus without a count', () => {
  for (const language of ['en', 'ar'] as const) {
    const name =
      language === 'ar'
        ? 'لماذا لا أستطيع رؤية هذه القيمة؟'
        : "Why can't I see this?";
    for (const [index, payload] of contextPayloads.entries()) {
      const input = contextInput();
      input.facts[index]!.fact.value = 7391;
      const shown = card(input, index, language);
      expect(within(shown).queryByRole('button', { name })).toBeNull();
      input.facts[index]!.fact.provenance = 'suppressed';
      const root = card(input, index, language);
      const block = root.querySelector<HTMLElement>('.context-withheld')!;
      const action = within(block).queryByRole('button', { name });
      expect(action, payload.family).not.toBeNull();
      expect(action!.getAttribute('aria-haspopup')).toBe('dialog');
      expect(exposedCounts(root, 7391)).toEqual([]);

      // jsdom has no modal methods. Exercise the platform calls and close event.
      const drawer = root.querySelector('dialog')!;
      const showModal = vi.fn();
      const close = vi.fn();
      Object.assign(drawer, { showModal, close });
      fireEvent.click(action!);
      expect(showModal).toHaveBeenCalledOnce();
      expect(drawer.querySelector('h3')?.textContent).toBe(name);
      expect(drawer.textContent).toContain(text(language, 'context.rule'));
      const alternative =
        payload.family === 'venue_busyness'
          ? 'context.nearbyTime'
          : 'context.wider';
      expect(drawer.textContent).toContain(text(language, alternative));
      expect(drawer.textContent).not.toMatch(/\p{Nd}/u);
      expect(exposedCounts(root, 7391)).toEqual([]);
      const dismiss = drawer.querySelector('button')!;
      expect(dismiss.textContent).toBe(text(language, 'drawer.close'));
      fireEvent.click(dismiss);
      expect(close).toHaveBeenCalledOnce();
      fireEvent(drawer, new Event('close'));
      expect(document.activeElement).toBe(action);
    }
  }
});
