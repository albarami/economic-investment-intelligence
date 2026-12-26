// @vitest-environment jsdom
import { cleanup, fireEvent } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { direction, text } from '../../src/i18n';
import { mountedStage } from './drawn-stage';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

for (const language of ['en', 'ar'] as const) {
  it(`keeps the ${language} camera usable with both rail menus closed`, async () => {
    const view = await mountedStage(language);
    const camera = vi.fn();
    Object.assign(view.handle, { camera, canFrameCountry: true });
    await view.change({});
    for (const action of [
      'country',
      'northUp',
      'zoomIn',
      'zoomOut',
      'recentre',
    ] as const) {
      const button = view.container.querySelector<HTMLButtonElement>(
        `[data-camera="${action}"]`,
      )!;
      expect(button.closest('details')).toBeNull();
      expect(button.closest('.camera-controls')?.getAttribute('dir')).toBe(
        direction(language),
      );
      fireEvent.click(button);
      expect(camera).toHaveBeenLastCalledWith(action);
    }
    for (const [panel, key] of [
      ['map-control-panel', 'map.controls'],
      ['layer-inspector', 'layers.choose'],
    ] as const) {
      const summary = view.container.querySelector(`.${panel} > summary`)!;
      expect(summary.textContent).toBe(text(language, key));
      expect(summary.getAttribute('title')).toBe(text(language, key));
      fireEvent.click(summary);
      expect(summary.parentElement?.hasAttribute('open')).toBe(true);
    }
    const east = view.container.querySelector(
      '.map-control-panel [data-camera="east"]',
    )!;
    expect(east.closest('[dir]')?.getAttribute('dir')).toBe('ltr');
    fireEvent.click(east);
    expect(camera).toHaveBeenLastCalledWith('east');
    expect(
      view.container.querySelector('.map-control-panel [data-clock]'),
    ).not.toBeNull();
  });
}
