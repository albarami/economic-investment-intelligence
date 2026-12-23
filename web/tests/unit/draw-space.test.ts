// @vitest-environment jsdom
import { readFileSync } from 'node:fs';
import { createElement } from 'react';
import { cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, expect, it } from 'vitest';

import { DrawTools } from '../../src/controls/DrawTools';
import { direction, text } from '../../src/i18n';
import { registerPort, releasePort } from '../../src/state/area-actions';
import { clearArea } from '../../src/state/store';
import { plainPort } from '../fixtures/plain-port';

const css = readFileSync('src/styles/answer.css', 'utf8');
let token: number;
afterEach(() => {
  cleanup();
  releasePort(token);
  clearArea();
});

it('opens and collapses the standalone tools above the modes and credits', () => {
  token = registerPort(plainPort(390, 844));
  const view = render(createElement(DrawTools, { language: 'en' }));
  for (const language of ['en', 'ar'] as const) {
    view.rerender(createElement(DrawTools, { language }));
    const menu =
      view.container.querySelector<HTMLDetailsElement>('details.draw-tools');
    expect(menu?.open).toBe(true);
    expect(menu!.dir).toBe(direction(language));
    const handle = menu!.querySelector('summary')!;
    expect(handle.textContent).toBe(text(language, 'draw.tools'));
    fireEvent.click(handle);
    expect(menu!.open).toBe(false);
    fireEvent.click(handle);
    fireEvent.click(view.getByText(text(language, 'draw.travel')));
    expect(menu!.querySelectorAll('[data-preset]')).toHaveLength(6);
    expect(menu!.open).toBe(true);
  }
  // The first two shared rows are the drawing surface. Natural row heights
  // below it belong to the mode reasons, operational state and credits.
  expect(css).toMatch(
    /\.stage-plain:has\(\+ details\.draw-tools\)\s*\{[^}]*grid-template-rows: subgrid;/,
  );
  expect(css).toMatch(
    /\.stage-plain \+ details\.draw-tools\s*\{[^}]*grid-row: 1 \/ 3;[^}]*max-block-size: 100%;/,
  );
  expect(css).toMatch(
    /\.stage-plain:has\(\+ details\.draw-tools\) > \.area-overlay\s*\{[^}]*grid-row: 1 \/ 3;/,
  );
});
