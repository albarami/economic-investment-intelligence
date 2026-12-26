// @vitest-environment jsdom
import { cleanup, fireEvent, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { text } from '../../src/i18n';
import responses from '../fixtures/public-layer-responses.json';

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  history.replaceState(null, '', '/');
});

for (const language of ['en', 'ar'] as const) {
  it.each(['same', 'different'])(
    'T6 %s edition with an unknown key, ' + language,
    async (edition) => {
      // One fresh page per case. Use the real API readers over invented replies.
      vi.resetModules();
      vi.useFakeTimers();
      const { FRAME, overlay, mapBoot } =
        await import('../fixtures/pressed-map');
      vi.doMock('../../src/stage/layers/overlay', () => overlay);
      vi.doMock('../../src/stage/map-boot', () => mapBoot);
      const { mountPage, pressGround, card, press } =
        await import('../fixtures/pressed-page');
      const { getArea } = await import('../../src/state/store');
      const { root, service } = await mountPage({ language });
      const original = 'abcdef0123456789';
      const headers = new Headers({ 'EII-Edition': original });
      const { fetchLike, chainFetch } = service;
      vi.spyOn(service, 'fetchLike').mockImplementation(async (...args) => ({
        ...(await fetchLike(...args)),
        headers,
      }));
      await pressGround(FRAME / 2, FRAME / 2);
      const place = getArea().choice;
      expect(place?.phase).toBe('accepted');
      const question =
        card(root)!.querySelector<HTMLElement>('[data-question]')!;
      const asked = question.dataset.question;
      expect(asked).toBe('electricity_growth');
      const reload = vi.fn();
      vi.stubGlobal('location', {
        href: location.href,
        search: location.search,
        reload,
      });
      const changed = edition === 'different';
      const json = vi.fn(async () => ({
        ...responses.zone_electricity_growth,
        unexpected: true,
      }));
      const layer = vi
        .spyOn(service, 'chainFetch')
        .mockImplementation(async () => ({
          ok: true,
          headers: changed
            ? new Headers({ 'EII-Edition': '2222222222222222' })
            : headers,
          json,
        }));
      await press(question);
      expect(layer).toHaveBeenCalledTimes(1);
      expect(
        root.querySelector('.opening-app')?.getAttribute('data-opening-scene'),
      ).toBe('area');
      expect(
        screen
          .getByText(text(language, 'layers.unavailable'))
          .getAttribute('role'),
      ).toBe('alert');
      const button = text(language, 'opening.reload');
      function checkNotice() {
        const expected = changed ? 1 : 0;
        const message = screen.queryAllByText(
          text(language, 'opening.updated'),
        );
        expect(message).toHaveLength(expected);
        if (changed) expect(message[0]?.getAttribute('role')).toBe('status');
        expect(screen.queryAllByRole('button', { name: button })).toHaveLength(
          expected,
        );
        expect(getArea().choice).toStrictEqual({
          ...place,
          questions: [asked],
        });
        expect(root.querySelectorAll('[data-part="pin"]')).toHaveLength(1);
        expect(root.querySelectorAll('[data-part="outline"]')).toHaveLength(1);
        expect(reload).not.toHaveBeenCalled();
      }
      checkNotice();
      expect(json).toHaveBeenCalledTimes(changed ? 0 : 1);
      // Original-edition replies arrive when the opening becomes active again.
      layer.mockImplementation(async (path) => ({
        ...(await chainFetch(path)),
        headers,
      }));
      await press(root.querySelector('[data-action="back-to-place"]'));
      expect(
        root.querySelector('.opening-app')?.getAttribute('data-opening-scene'),
      ).toBe('opening');
      checkNotice();
      expect(
        card(root)?.querySelector<HTMLElement>('[data-asked]')?.dataset
          .question,
      ).toBe(asked);
      if (changed) {
        fireEvent.click(screen.getByRole('button', { name: button }));
        expect(reload).toHaveBeenCalledTimes(1);
      }
    },
  );
}
