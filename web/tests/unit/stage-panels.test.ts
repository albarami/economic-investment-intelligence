// @vitest-environment jsdom
import { readFileSync } from 'node:fs';
import { cleanup, fireEvent } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';

import { direction, text } from '../../src/i18n';
import { mountedStage } from './drawn-stage';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it('reserves a separate row for the mounted map and evidence menus between drawing and attribution', async () => {
  for (const language of ['en', 'ar'] as const) {
    const view = await mountedStage(language);
    const panels = view.container.querySelector<HTMLElement>('.stage-panels');
    expect(panels?.dir).toBe(direction(language));
    expect(panels!.querySelector('.layer-inspector')).not.toBeNull();
    const summary = panels!.querySelector('.map-control-panel > summary')!;
    expect(summary.textContent).toBe(text(language, 'map.controls'));
    fireEvent.click(summary);
    expect(panels!.querySelector('#map-reason-photoreal')).not.toBeNull();
    expect(panels!.contains(view.plate())).toBe(false);
    expect(panels!.querySelector('.stage-credits')).toBeNull();
    view.unmount();
  }
  const css = readFileSync('src/styles/answer.css', 'utf8');
  expect(css).toMatch(/\.drawing-disclosure\s*\{[^}]*grid-row: 1;/);
  expect(css).toMatch(/\.stage-panels\s*\{[^}]*grid-row: 2;/);
  expect(css).toMatch(/\.stage-credits\s*\{[^}]*grid-row: 3;/);
});
