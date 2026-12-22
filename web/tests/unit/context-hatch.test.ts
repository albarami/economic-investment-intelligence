// @vitest-environment jsdom
import { cleanup } from '@testing-library/react';
import { afterEach, expect, it } from 'vitest';
import { contrastFloor, contrastRatio } from '../audit/floors';
import { contextInput } from '../fixtures/public-context';
import { CARD_STYLES } from '../question_lab/styles';
import { card } from './context-card';

const sheet = document.createElement('style');
afterEach(() => {
  cleanup();
  sheet.remove();
  delete document.documentElement.dataset.theme;
});

it('F06 draws a contrasting hatch on the locked block in both themes', () => {
  const input = contextInput();
  input.facts[0]!.fact.provenance = 'suppressed';
  const block = card(input, 0, 'ar').querySelector('.context-withheld')!;
  expect(block.querySelector('[data-shape="lock"]')).toBeTruthy();
  expect(block.textContent).toContain('قواعد الإفصاح');

  sheet.textContent = CARD_STYLES.join('\n');
  document.head.append(sheet);
  const band = block.firstElementChild!;
  expect(band.matches('.layer-hatch[aria-hidden="true"]')).toBe(true);
  expect(band.childNodes).toHaveLength(0);
  const hatch = Array.from(sheet.sheet!.cssRules).find(
    (rule): rule is CSSStyleRule =>
      rule instanceof CSSStyleRule &&
      rule.selectorText.endsWith('.layer-hatch') &&
      band.matches(rule.selectorText),
  );
  expect(hatch, 'hatch on the withheld card').toBeDefined();
  expect(hatch!.style.getPropertyValue('block-size')).toBe(
    'var(--eii-space-3)',
  );
  expect(hatch!.style.getPropertyValue('background-color')).toBe(
    'var(--eii-surface-1)',
  );
  const image = hatch!.style.getPropertyValue('background-image');
  expect(image).toContain('repeating-linear-gradient(');
  expect(image).toContain('var(--eii-line-strong) 0 var(--eii-thread)');
  expect(image).toContain('transparent var(--eii-thread) var(--eii-space-2)');
  for (const theme of ['light', 'dark']) {
    document.documentElement.dataset.theme = theme;
    const tokens = getComputedStyle(document.documentElement);
    const ratio = contrastRatio(
      tokens.getPropertyValue('--eii-line-strong').trim(),
      tokens.getPropertyValue('--eii-surface-1').trim(),
    );
    expect(ratio, theme).toBeGreaterThanOrEqual(
      contrastFloor('required-graphic'),
    );
  }
});
