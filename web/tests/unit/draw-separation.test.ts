// @vitest-environment jsdom
import type { Page } from '@playwright/test';
import { afterEach, expect, it, vi } from 'vitest';
import { drawProblems, drawSpec } from '../audit/draw-audit';

vi.mock('../audit/opening-audit', () => ({
  auditReport: async () => ({ problems: [], contrast: [] }),
}));

afterEach(() => {
  document.body.replaceChildren();
  vi.restoreAllMocks();
});

it('checks the active menu against each mode, reason, status and credit, including hit testing', async () => {
  const spec = drawSpec([]);
  const targets = [
    '.map-controls',
    '.map-mode-switch',
    '#map-reason-satellite',
    '#map-reason-photoreal',
    '.operational-meter',
    '.stage-credits',
  ];
  for (const target of targets) {
    expect(spec.apart).toContainEqual(['.draw-tools', target]);
  }
  expect(spec.inside).toContainEqual(['.brief p', '.brief']);
  expect(spec.inside).toContainEqual(['.brief', '.brief-column']);
  expect(spec.critical).toContain('.brief p');
  expect(spec.clipped).toContain('.map-mode-switch p');
  expect(spec.focus).toContain('.draw-tools > summary');
  expect(spec.focus).toContain('.map-mode-switch button:enabled');

  // jsdom has no hit testing. Supply the actual hit independently of the
  // bounding boxes, including a descendant and a covering sibling.
  document.body.innerHTML = `
    <details open class="draw-tools"><summary>Tools</summary></details>
    <div class="map-mode-switch"><button><span>Map</span></button></div>
    <div class="operational-meter"><span class="chip" hidden></span></div>`;
  const hidden = document.querySelector<HTMLElement>('[hidden]')!;
  hidden.checkVisibility = () => false;
  hidden.scrollIntoView = vi.fn();
  const panel = document.querySelector('details')!;
  panel.scrollTop = 7;
  const control = document.querySelector('button')!;
  const menu = document.querySelector('summary')!;
  for (const node of [control, menu]) {
    node.getBoundingClientRect = () =>
      new DOMRect(node === menu ? 0 : 100, 0, 44, 44);
    node.checkVisibility = () => true;
    node.scrollIntoView = vi.fn(() => {
      panel.scrollTop = 0;
    });
  }
  const page = {
    keyboard: { press: vi.fn() },
    evaluate: (fn: (input: unknown) => unknown, input: unknown) => fn(input),
  } as unknown as Page;
  const hit = vi.fn((x: number) => (x < 100 ? menu : control.firstChild));
  Object.defineProperty(document, 'elementFromPoint', {
    configurable: true,
    value: hit,
  });
  expect(await drawProblems(page, [])).toEqual([]);
  expect(hidden.scrollIntoView).not.toHaveBeenCalled();
  expect(menu.scrollIntoView).toHaveBeenCalled();
  expect(panel.scrollTop).toBe(7);
  expect(hit).toHaveBeenCalledWith(122, 22);
  hit.mockReturnValue(menu);
  expect(await drawProblems(page, [])).toEqual(['draw-target-covered']);
});
