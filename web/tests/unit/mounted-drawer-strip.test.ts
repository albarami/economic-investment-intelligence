// @vitest-environment jsdom
// S3-T10: the declared rules that start the mounted source drawer below the
// top bar on laptop and wall, and that run the map credits of the area page
// as plain lines; the one width rule that the shell and the stylesheet share;
// and the text sizes that hold below 1600 px. jsdom reads declarations and
// lays nothing out. A browser must still prove: that the drawer's upper edge
// is at or below the bar's lower edge and its lower edge inside the window,
// that Reset is hit at its centre and at its lower edge
// (web/tests/audit/opening.spec.ts), and that the strip is at most a quarter
// of the map area with every credit line readable
// (web/tests/audit/building-credits.mjs).
import { existsSync, readFileSync } from 'node:fs';
import { afterAll, expect, it } from 'vitest';

const sheet = document.createElement('style');
sheet.textContent = readFileSync('src/styles/answer.css', 'utf8');
document.head.append(sheet);
afterAll(() => sheet.remove());

const LAPTOP = '(min-width: 1200px)';
const SMALLER = '(max-width: 1199px)';
const MOUNTED = '.mounted-opening';
const OPENING = `${MOUNTED}[data-opening-scene="opening"]`;
const AREA = `${MOUNTED}[data-opening-scene="area"]`;
// The source drawer is an aside. The browser's own dialog of the Brief
// ("Why can't I see this?") carries the same class and must not move.
const DRAWER = 'aside.drawer';
// The row under the bar, while the source drawer is open in it.
const AREA_ROW = `${AREA} .shell:has(> ${DRAWER})`;
const STRIP = `${MOUNTED} .stage:has(+ .drawing-disclosure) > .stage-credits`;
const OPENING_STRIP = '[data-opening-scene="opening"] .stage-credits';
const VARIABLE = /^var\(--[a-z-]+\)$/;
const SPACE = /^var\(--eii-space-\d\)$/;

interface Placed {
  selector: string;
  media: string | null;
  style: CSSStyleDeclaration;
}

/** One selector list as its parts; a comma inside brackets stays in its part. */
function parts(list: string): string[] {
  const found: string[] = [];
  let depth = 0;
  let part = '';
  for (const char of list) {
    if (char === '(' || char === '[') depth += 1;
    if (char === ')' || char === ']') depth -= 1;
    if (char === ',' && depth === 0) {
      found.push(part);
      part = '';
    } else part += char;
  }
  return [...found, part].map((item) =>
    item.trim().replace(/\s+/g, ' ').replaceAll("'", '"'),
  );
}

/** Every style rule with the media query that holds it, or null outside one. */
function placed(list: CSSRuleList, media: string | null = null): Placed[] {
  return Array.from(list).flatMap((rule): Placed[] => {
    if (rule instanceof CSSMediaRule)
      return placed(rule.cssRules, rule.media.mediaText);
    if (!(rule instanceof CSSStyleRule)) return [];
    return parts(rule.selectorText).map((selector) => ({
      selector,
      media,
      style: rule.style,
    }));
  });
}

const rules = placed(sheet.sheet!.cssRules);

/** The last value this selector declares for the property at that placement. */
function declared(
  selector: string,
  name: string,
  media: string | null = null,
): string | undefined {
  return rules
    .filter((rule) => rule.selector === selector && rule.media === media)
    .map((rule) => rule.style.getPropertyValue(name))
    .filter(Boolean)
    .at(-1);
}

/** A declared value on one line, as a formatter may wrap a long one. */
function flat(value: string | undefined): string | undefined {
  return value
    ?.replace(/\s+/g, ' ')
    .replace(/\(\s+/g, '(')
    .replace(/\s+\)/g, ')');
}

/** A mounted page in one scene, with the source drawer open in its shell. */
function mountedPage(scene: 'area' | 'opening') {
  const page = document.createElement('div');
  page.className = 'opening-app mounted-opening';
  page.dataset.openingScene = scene;
  const shell = page.appendChild(document.createElement('div'));
  shell.className = 'shell';
  const drawer = shell.appendChild(document.createElement('aside'));
  drawer.className = 'drawer';
  return { page, shell, drawer };
}

it('starts the drawer of the area page at the lower edge of the bar’s row, by the layout and by no length', () => {
  // The bar's row sizes itself, and the row under it takes the rest.
  expect(declared(`.opening-app${MOUNTED}`, 'grid-template-rows')).toBe(
    'auto minmax(0, 1fr)',
  );
  // That row holds the open drawer, so the fixed sheet is placed inside it.
  expect(declared(AREA_ROW, 'contain', LAPTOP)).toBe('layout');
  expect(declared('.drawer', 'position')).toBe('fixed');
  expect(declared('.drawer', 'inset-block')).toBe('0px');
  // No rule gives the drawer of the area page an upper edge of its own.
  const { drawer } = mountedPage('area');
  const edges = rules.filter(
    (rule) =>
      ['inset', 'inset-block', 'inset-block-start', 'top'].some(
        (name) => rule.style.getPropertyValue(name) !== '',
      ) && drawer.matches(rule.selector),
  );
  expect(edges.map((rule) => [rule.selector, rule.media])).toEqual([
    ['.drawer', null],
  ]);
});

// A bar of one row; a label that breaks in two makes that row taller, and the
// drawer follows its real edge (the browser cases with the taller bar).
it('keeps the bar in one row on laptop and wall, so that no second row moves its lower edge', () => {
  const wrapping = rules.filter(
    (rule) =>
      rule.selector.endsWith(' .topbar') &&
      rule.style.getPropertyValue('flex-wrap') === 'wrap',
  );
  expect(wrapping.map((rule) => [rule.selector, rule.media])).toEqual([
    [`${MOUNTED} .topbar`, '(max-width: 767px)'],
  ]);
  expect(declared(`${OPENING} .topbar`, 'flex-wrap')).toBe('nowrap');
});

it('starts it below the floating bar of the opening, by that bar’s measured lower edge, and by its inset and its buttons’ height while nothing is measured', () => {
  const inset = declared(`${OPENING} .topbar`, 'inset-block-start');
  const button = declared('.opening-app button', 'min-block-size');
  expect(inset).toMatch(VARIABLE);
  expect(button).toMatch(VARIABLE);
  // The property that the page's script writes, read from its source.
  const helper = 'src/app/bar-edge.ts';
  const edge = /export const BAR_EDGE = '(--[a-z-]+)';/.exec(
    existsSync(helper) ? readFileSync(helper, 'utf8') : '',
  )?.[1];
  expect(edge, 'the property of the measured edge').toBeDefined();
  expect(
    flat(declared(`${OPENING} ${DRAWER}`, 'inset-block-start', LAPTOP)),
  ).toBe(`calc(var(${edge}, calc(${inset} + ${button})) + var(--eii-space-4))`);
});

// What the drawer does inside itself, at every width: its head stays in sight
// while its text scrolls. Neither rule gives the drawer itself another place.
const INSIDE = [DRAWER, `${DRAWER} > .drawer-top`];

/** Every rule of the source drawer but the two of INSIDE. */
function placingRules(): Placed[] {
  return rules.filter(
    (rule) => rule.selector.includes(DRAWER) && !INSIDE.includes(rule.selector),
  );
}

it('keeps the head of the source drawer in sight, by its own two rules and no property that moves the drawer', () => {
  const inside = rules.filter((rule) => INSIDE.includes(rule.selector));
  expect(inside.map((rule) => [rule.selector, rule.media])).toEqual([
    [DRAWER, null],
    [`${DRAWER} > .drawer-top`, null],
  ]);
  expect(Array.from(inside[0]!.style)).toEqual([
    'padding-block-start',
    'scroll-padding-block-start',
  ]);
  expect(declared(`${DRAWER} > .drawer-top`, 'position')).toBe('sticky');
  expect(declared(`${DRAWER} > .drawer-top`, 'inset-block-start')).toBe('0px');
});

it('moves the drawer on laptop and wall only, and leaves it a fixed sheet that ends at the window and scrolls', () => {
  // Every rule that places the source drawer: by the row that holds it on
  // the area page, by its own upper edge in the opening.
  const placing = placingRules();
  expect(
    placing.map((rule) => [rule.selector, Array.from(rule.style)]),
  ).toEqual([
    [AREA_ROW, ['contain', 'z-index']],
    [`${OPENING} ${DRAWER}`, ['inset-block-start']],
  ]);
  for (const rule of placing) expect(rule.media, rule.selector).toBe(LAPTOP);
  // Every rule that places a drawer under something else, by any element.
  const scoped = rules.filter((rule) => /\s\S*\.drawer$/.test(rule.selector));
  expect(scoped.map((rule) => rule.selector)).toEqual([`${OPENING} ${DRAWER}`]);
  // The row keeps the drawer above the bar's own panels, as before.
  expect(declared(AREA_ROW, 'z-index', LAPTOP)).toBe(
    declared('.drawer', 'z-index'),
  );
  expect(declared('.drawer', 'position')).toBe('fixed');
  expect(declared('.drawer', 'inset-block')).toBe('0px');
  expect(declared('.drawer', 'overflow')).toBe('auto');
  // Below 1200 px the sheet keeps the whole height of the window.
  expect(declared('.drawer', 'block-size', SMALLER)).toBe('100%');
  expect(declared('.drawer', 'inset-inline', SMALLER)).toBe('0px');
});

it('moves the source drawer alone, never the browser’s own dialog of the same class', () => {
  const page = document.createElement('div');
  page.className = 'opening-app mounted-opening';
  page.dataset.openingScene = 'opening';
  const drawer = page.appendChild(document.createElement('aside'));
  const dialog = page.appendChild(document.createElement('dialog'));
  drawer.className = dialog.className = 'drawer';
  const moving = rules.filter(
    (rule) =>
      rule.media === LAPTOP &&
      rule.style.getPropertyValue('inset-block-start') !== '' &&
      drawer.matches(rule.selector),
  );
  expect(moving.map((rule) => rule.selector)).toEqual([`${OPENING} ${DRAWER}`]);
  for (const rule of rules)
    if (rule.style.getPropertyValue('inset-block-start') !== '')
      expect(dialog.matches(rule.selector), rule.selector).toBe(false);
  // The row of the area page holds the open source drawer, and nothing else:
  // not the same row with the browser's dialog in it, not the opening's.
  const area = mountedPage('area');
  expect(area.shell.matches(AREA_ROW)).toBe(true);
  area.drawer.replaceWith(dialog);
  expect(area.shell.matches(AREA_ROW)).toBe(false);
  expect(mountedPage('opening').shell.matches(AREA_ROW)).toBe(false);
});

it('frees Reset in the shell by the very condition that lowers the drawer in the stylesheet', () => {
  const shell = readFileSync('src/shell/AnswerShell.tsx', 'utf8');
  // The state that frees Reset is one read of one named query.
  const read = /\n {2}const wide = useMedia\((\w+)\);\n/.exec(shell);
  expect(read, 'the state that frees Reset').not.toBeNull();
  const query = new RegExp(`\\nconst ${read?.[1]} = '([^']+)';\\n`).exec(
    shell,
  )?.[1];
  expect(query, 'the query of that state').toBeDefined();
  // The stylesheet places the drawer under that condition and no other.
  const placing = placingRules();
  expect(placing.length).toBeGreaterThan(0);
  expect([...new Set(placing.map((rule) => rule.media))]).toEqual([query]);
});

const tokens = document.createElement('style');
tokens.textContent = readFileSync('src/styles/tokens.css', 'utf8');
document.head.append(tokens);
afterAll(() => tokens.remove());

/** Whether a width condition of the token file holds in a window that wide. */
function holdsAt(media: string, width: number): boolean {
  const not = /^not all and (.+)$/.exec(media);
  if (not) return !holdsAt(not[1]!, width);
  const edge = /^\((max|min)-width: (\d+)px\)$/.exec(media);
  if (!edge) throw new Error(`fixture: unread condition ${media}`);
  const at = Number(edge[2]);
  return edge[1] === 'max' ? width <= at : width >= at;
}

/** The text sizes of one language in a window that wide: the last rule wins. */
function sizesAt(width: number, language: 'en' | 'ar'): Record<string, string> {
  const found: Record<string, string> = {};
  for (const rule of placed(tokens.sheet!.cssRules)) {
    if (rule.media !== null && !holdsAt(rule.media, width)) continue;
    if (rule.selector !== ':root' && rule.selector !== `:lang(${language})`)
      continue;
    for (const name of Array.from(rule.style))
      if (/^--eii-(type|num)-/.test(name))
        found[name] = rule.style.getPropertyValue(name).trim();
  }
  return found;
}

for (const language of ['en', 'ar'] as const)
  it(`holds the laptop text sizes at every width below 1600 px, a fraction below it too (${language})`, () => {
    const laptop = sizesAt(1440, language);
    expect(laptop['--eii-type-label']).toBe(
      language === 'en'
        ? '500 14px/20px var(--eii-font-latin)'
        : '500 16px/26px var(--eii-font-arabic)',
    );
    for (const width of [1200, 1599, 1599.2, 1599.98, 1600])
      expect(sizesAt(width, language), `${width} px`).toEqual(laptop);
  });

it('runs the credit texts of the area page as plain text, as the opening does', () => {
  for (const name of [
    'display',
    'padding',
    'min-inline-size',
    'min-block-size',
    'border',
    'background',
    'font',
    'white-space',
  ]) {
    const opening = declared(`${OPENING_STRIP} span.chip`, name);
    expect(opening, name).toBeTruthy();
    expect(declared(`${STRIP} span.chip`, name), name).toBe(opening);
  }
  expect(declared(`${STRIP} span.chip`, 'display')).toBe('inline');
  expect(declared(`${STRIP} span.chip`, 'min-block-size')).toBe('0px');
  const date = 'span.chip[data-kind="calendar_date"]';
  const whole = declared(`${OPENING_STRIP} ${date}`, 'white-space');
  expect(whole).toBe('nowrap');
  expect(declared(`${STRIP} ${date}`, 'white-space')).toBe(whole);
  const run = declared(`${OPENING_STRIP} bdi`, 'font');
  expect(run).toMatch(VARIABLE);
  expect(declared(`${STRIP} bdi`, 'font')).toBe(run);
});

it('lets one credit follow another on the same line', () => {
  expect(declared(`${STRIP} > p`, 'display')).toBe('inline');
});

it('parts one credit from the next by a gap of the spacing scale', () => {
  const gap = declared(`${STRIP} > p + p`, 'margin-inline-start');
  expect(gap, 'the gap before a following credit').toBeDefined();
  expect(gap).toMatch(SPACE);
});

// The reader of the two-language contract (tests/question_lab/css.ts) refuses
// a stylesheet with a pseudo-element, so the gap is a margin, not a text.
it('writes no text of its own between the credits', () => {
  expect(
    rules
      .map((rule) => rule.selector)
      .filter((name) => name.includes('.stage-credits') && name.includes('::')),
  ).toEqual([]);
});

it('lets the strip take the width of the map area between its own margins', () => {
  expect(declared(STRIP, 'margin')).toMatch(SPACE);
  expect(declared(STRIP, 'max-inline-size')).toBe('none');
});

it('hides, clamps and scrolls nothing of the strip', () => {
  const strip = rules.filter((rule) => rule.selector.startsWith(STRIP));
  expect(strip.map((rule) => rule.selector)).toContain(STRIP);
  for (const rule of strip) {
    expect(rule.style.getPropertyValue('display'), rule.selector).not.toBe(
      'none',
    );
    for (const name of [
      'visibility',
      'opacity',
      'overflow',
      'overflow-x',
      'overflow-y',
      'overflow-block',
      'overflow-inline',
      'block-size',
      'height',
      'max-block-size',
      'max-height',
      'line-clamp',
      '-webkit-line-clamp',
      'text-overflow',
      'clip',
      'clip-path',
      'content-visibility',
    ])
      expect(
        rule.style.getPropertyValue(name),
        `${rule.selector} ${name}`,
      ).toBe('');
  }
});
