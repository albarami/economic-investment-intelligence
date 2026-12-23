// @vitest-environment jsdom
import { readFileSync } from 'node:fs';
import { afterAll, expect, it } from 'vitest';

const sheet = document.createElement('style');
sheet.textContent = readFileSync('src/styles/answer.css', 'utf8');
document.head.append(sheet);
afterAll(() => sheet.remove());

const rules = Array.from(sheet.sheet!.cssRules);
const small = rules.flatMap((rule) =>
  rule instanceof CSSMediaRule && rule.media.mediaText === '(max-width: 1199px)'
    ? Array.from(rule.cssRules)
    : [],
);

function sharedRule(rules: CSSRule[], state = '') {
  return rules.find((rule): rule is CSSStyleRule => {
    if (!(rule instanceof CSSStyleRule)) return false;
    const selectors = rule.selectorText.split(',').map((part) => part.trim());
    return ['a', 'summary'].every((tag) =>
      selectors.includes(`.opening-app ${tag}${state}`),
    );
  })?.style;
}

it('gives opening links and summaries a shared phone and tablet target', () => {
  const style = sharedRule(small);
  expect(style?.getPropertyValue('display')).toBe('inline-flex');
  expect(style?.getPropertyValue('align-items')).toBe('center');
  for (const axis of ['block', 'inline']) {
    expect(style?.getPropertyValue(`min-${axis}-size`)).toBe(
      'var(--eii-target-min)',
    );
  }
});

it('keeps a visible keyboard ring on both targets', () => {
  const style = sharedRule([...rules, ...small], ':focus-visible');
  expect(style?.getPropertyValue('outline')).toBe(
    'var(--eii-focus-ring) solid var(--eii-accent)',
  );
  expect(style?.getPropertyValue('outline-offset')).toBe(
    'var(--eii-focus-offset)',
  );
});

it('keeps layer chain focus rings clear of labels, links and scroll edges', () => {
  const chain = '[data-part="layer-chain"]';
  function property(selector: string, name: string) {
    return rules
      .filter((rule): rule is CSSStyleRule => rule instanceof CSSStyleRule)
      .filter((rule) =>
        rule.selectorText
          .split(',')
          .some((part) => part.trim().replaceAll("'", '"') === selector),
      )
      .map((rule) => rule.style.getPropertyValue(name))
      .filter(Boolean)
      .at(-1);
  }

  for (const section of [chain, `${chain} > div`]) {
    expect(property(section, 'margin-block-start')).toBe('var(--eii-space-3)');
    const button = `${section} > button`;
    expect(property(button, 'display')).toBe('block');
    expect(property(button, 'margin-block-end')).toBe('var(--eii-space-3)');
  }
  expect(property('.layer-inspector', 'scroll-padding-block')).toBe(
    'calc(var(--eii-focus-ring) + var(--eii-focus-offset))',
  );
});
