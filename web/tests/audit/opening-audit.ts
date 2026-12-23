import type { Page } from '@playwright/test';
import {
  ARABIC_LINE_HEIGHT_FLOOR,
  contrastFloor,
  contrastRatio,
  meetsFloor,
  type ContrastRole,
} from './floors';

/** Selector sets a screen audit measures. `name` prefixes its own codes. */
export interface AuditSpec {
  name: string;
  /** Elements that must sit fully inside the viewport. */
  critical: string;
  /** Copy checked for clipping, Arabic leading (at least 1.6) and tracking. */
  clipped: string;
  /** DES-15 text: 7:1 for text and text-2, 4.5:1 for text-3. */
  contrast: string;
  /** Targets checked for size, viewport overflow and 3:1 boundary contrast. */
  controls: string;
  /** Elements that must carry the interface direction. */
  groups?: string;
  /** (inner, outer) pairs whose inner box stays inside the outer box. */
  inside?: readonly (readonly [string, string])[];
  /** Pairs whose boxes never overlap. */
  apart?: readonly (readonly [string, string])[];
  /** Control groups whose DOM order is their reading order. */
  order?: readonly AuditOrder[];
  /** Interactive elements that must show a focus ring. */
  focus?: string;
  westernChips?: boolean;
}

export interface AuditOrder {
  scope: string;
  /** Reads this attribute; unset derives tool, preset, part then index. */
  attribute?: string;
  expected: readonly string[];
}

interface ColorPair {
  selector: string;
  foreground: string;
  background: string;
  role: ContrastRole | 'unknown';
}

export interface ContrastRow extends ColorPair {
  ratio: number;
  floor: number;
}

export interface AuditReport {
  problems: string[];
  contrast: ContrastRow[];
}

const OPENING_SPEC: AuditSpec = {
  name: 'opening',
  westernChips: true,
  critical:
    '[data-scene="opening"] h1,[data-action="guided-story"],[data-journey="site"]',
  clipped:
    '.public-opening h1,.public-story h1,.resolve-picker label,.public-context-card p',
  contrast:
    '.public-opening button,.public-opening h1,.public-opening p,.topbar button,.camera-controls button,.map-control-panel > summary,.layer-inspector > summary,.stage-credits,.context-legend',
  controls:
    '.public-opening button,.topbar button,.camera-controls button,.map-control-panel > summary,.layer-inspector > summary',
};

/** Audits actual layout and accessible copy. It is also used on planted defects. */
export async function auditReport(
  page: Page,
  spec: AuditSpec,
): Promise<AuditReport> {
  // Playwright serializes the page callback without its module imports.
  const input = { ...spec, arabicFloor: ARABIC_LINE_HEIGHT_FLOOR };
  const { problems, pairs } = await page.evaluate((spec) => {
    const problems: string[] = [];
    const pairs: ColorPair[] = [];
    if (document.documentElement.scrollWidth > innerWidth)
      problems.push('page-overflow');
    const critical = document.querySelectorAll<HTMLElement>(spec.critical);
    for (const node of critical) {
      const rect = node.getBoundingClientRect();
      if (
        rect.top < 0 ||
        rect.bottom > innerHeight ||
        rect.left < 0 ||
        rect.right > innerWidth
      )
        problems.push(`${spec.name}-outside-viewport`);
    }
    const stage = document.querySelector<HTMLElement>('.stage');
    const sheet = document.querySelector<HTMLElement>('.answer-sheet');
    if (
      stage &&
      document.querySelector('.stage-host canvas') &&
      !document.querySelector(
        '[role="dialog"],.map-control-panel[open],.layer-inspector[open]',
      )
    ) {
      const rect = stage.getBoundingClientRect();
      const sheetBox = sheet?.getBoundingClientRect();
      const bottom =
        sheetBox && sheetBox.width > 0
          ? Math.min(rect.bottom, sheetBox.top)
          : Math.min(rect.bottom, innerHeight);
      const hit = document.elementFromPoint(
        rect.x + rect.width / 2,
        rect.y + (bottom - rect.y) / 2,
      );
      if (!hit?.closest('.stage-host,.area-overlay'))
        problems.push('map-hidden-by-controls');
    }
    const html = document.documentElement;
    const expected = html.lang === 'ar' ? 'rtl' : 'ltr';
    const shell = document.querySelector<HTMLElement>('.shell');
    if (shell?.dir !== expected) problems.push('wrong-reading-direction');
    if (document.querySelector('.stage')?.getAttribute('dir') !== 'ltr')
      problems.push('mirrored-map');
    if (spec.groups)
      for (const element of document.querySelectorAll<HTMLElement>(
        spec.groups,
      )) {
        if (!element.checkVisibility()) continue;
        if (getComputedStyle(element).direction !== expected)
          problems.push('wrong-group-direction');
      }
    for (const [inner, outer] of spec.inside ?? []) {
      const innerNode = document.querySelector(inner);
      const outerNode = document.querySelector(outer);
      if (!innerNode || !outerNode) continue;
      const innerRect = innerNode.getBoundingClientRect();
      const outerRect = outerNode.getBoundingClientRect();
      if (innerRect.width === 0 || innerRect.height === 0) continue;
      if (
        innerRect.top < outerRect.top - 1 ||
        innerRect.bottom > outerRect.bottom + 1 ||
        innerRect.left < outerRect.left - 1 ||
        innerRect.right > outerRect.right + 1
      )
        problems.push(`${spec.name}-outside-container`);
    }
    for (const [a, b] of spec.apart ?? []) {
      const aNode = document.querySelector(a);
      const bNode = document.querySelector(b);
      if (!aNode || !bNode) continue;
      const aRect = aNode.getBoundingClientRect();
      const bRect = bNode.getBoundingClientRect();
      if (
        aRect.width === 0 ||
        aRect.height === 0 ||
        bRect.width === 0 ||
        bRect.height === 0
      )
        continue;
      const overlap =
        Math.min(aRect.right, bRect.right) - Math.max(aRect.left, bRect.left) >
          1 &&
        Math.min(aRect.bottom, bRect.bottom) - Math.max(aRect.top, bRect.top) >
          1;
      if (overlap) problems.push(`${spec.name}-overlap`);
    }
    for (const group of spec.order ?? []) {
      const keys = [...document.querySelectorAll<HTMLElement>(group.scope)].map(
        (element) =>
          (group.attribute
            ? element.getAttribute(group.attribute)
            : (element.dataset.tool ??
              element.dataset.preset ??
              element.dataset.part ??
              element.dataset.index)) ?? '',
      );
      if (
        keys.length !== group.expected.length ||
        keys.some((key, index) => key !== group.expected[index])
      )
        problems.push(`${spec.name}-reading-order`);
    }
    const prior =
      spec.focus && document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null;
    if (spec.focus)
      for (const element of document.querySelectorAll<HTMLElement>(
        spec.focus,
      )) {
        if (!element.checkVisibility()) continue;
        element.focus();
        const style = getComputedStyle(element);
        if (style.outlineStyle === 'none' || style.outlineWidth === '0px')
          problems.push('focus-hidden');
      }
    if (prior?.isConnected) prior.focus();
    const nonWestern = /[\u0660-\u0669\u06f0-\u06f9]/u;
    if (spec.westernChips) {
      for (const chip of document.querySelectorAll('[data-fact-chip]')) {
        if (nonWestern.test(chip.textContent ?? ''))
          problems.push('chip-non-western-digit');
        for (const id of chip.getAttribute('aria-labelledby')?.split(/\s+/) ??
          []) {
          if (nonWestern.test(document.getElementById(id)?.textContent ?? ''))
            problems.push('chip-non-western-name');
        }
      }
    }
    const walker = document.createTreeWalker(
      document.body,
      NodeFilter.SHOW_TEXT,
    );
    while (walker.nextNode()) {
      const node = walker.currentNode;
      const parent = node.parentElement;
      if (
        !parent ||
        !parent.checkVisibility() ||
        parent.closest('script,style,option,[data-fact-chip]')
      )
        continue;
      if (/\p{Nd}/u.test(node.textContent ?? ''))
        problems.push('loose-numeral');
      if (originWord(node.textContent ?? '')) problems.push('origin-word');
    }
    for (const node of document.querySelectorAll<HTMLElement>(
      '[aria-label],[aria-description],[title],[alt]',
    )) {
      const inChip = Boolean(node.closest('[data-fact-chip]'));
      for (const name of ['aria-label', 'aria-description', 'title', 'alt']) {
        const value = node.getAttribute(name);
        if (!value) continue;
        if (spec.westernChips && inChip && nonWestern.test(value))
          problems.push('chip-non-western-name');
        if (!inChip && /\p{Nd}/u.test(value))
          problems.push('accessible-numeral');
        if (originWord(value)) problems.push('accessible-origin');
      }
    }
    for (const element of document.querySelectorAll<HTMLElement>(
      spec.clipped,
    )) {
      if (!element.checkVisibility()) continue;
      const style = getComputedStyle(element);
      if (
        element.scrollWidth > element.clientWidth + 1 ||
        element.scrollHeight > element.clientHeight + 1
      )
        problems.push('clipped-copy');
      if (html.lang === 'ar') {
        const leading =
          parseFloat(style.lineHeight) / parseFloat(style.fontSize);
        if (
          !(leading >= spec.arabicFloor) ||
          parseFloat(style.letterSpacing || '0') > 0
        )
          problems.push('arabic-type');
      }
    }
    for (const caveat of document.querySelectorAll<HTMLElement>(
      '[data-caveat="night_lights_not_activity"] bdi',
    )) {
      if (
        caveat.checkVisibility() &&
        getComputedStyle(caveat).direction !== expected
      )
        problems.push('wrong-caveat-direction');
    }
    function originWord(value: string): boolean {
      return /(?:^|\W)(?:Public|Synthetic|Simulated)(?:$|\W)|علني|اصطناعي|بالمحاكاة/iu.test(
        value,
      );
    }
    const transparent = ['transparent', 'rgba(0, 0, 0, 0)'];
    function background(node: HTMLElement | null): string {
      while (node) {
        const color = getComputedStyle(node).backgroundColor;
        if (!transparent.includes(color)) return color;
        node = node.parentElement;
      }
      return 'rgb(255, 255, 255)';
    }
    // Resolve hex tokens to the same CSSOM representation as computed color.
    const theme = getComputedStyle(html);
    const palette = (['text', 'text-2', 'text-3'] as const).map((role) => {
      const swatch = document.createElement('span').style;
      swatch.color = theme.getPropertyValue(`--eii-${role}`).trim();
      return { role, color: swatch.color };
    });
    for (const element of document.querySelectorAll<HTMLElement>(
      spec.contrast,
    )) {
      if (!element.checkVisibility()) continue;
      const style = getComputedStyle(element);
      // A map canvas is not a DOM background. Credits need an opaque plate;
      // an inherited colour cannot establish contrast against its pixels.
      if (
        element.matches('.stage-credits') &&
        transparent.includes(style.backgroundColor)
      )
        problems.push('attribution-plate');
      const token = palette.find(({ color }) => color === style.color);
      pairs.push({
        selector: element.matches('.stage-credits')
          ? '.stage-credits'
          : element.tagName.toLowerCase(),
        foreground: style.color,
        background: background(element),
        role: token?.role ?? 'unknown',
      });
    }
    function borderColors(node: HTMLElement) {
      const style = getComputedStyle(node);
      const colors = new Set<string>();
      for (const side of ['top', 'right', 'bottom', 'left']) {
        const edge = `border-${side}`;
        if (parseFloat(style.getPropertyValue(`${edge}-width`)) > 0)
          colors.add(style.getPropertyValue(`${edge}-color`));
      }
      return colors;
    }
    function measureBoundary(element: HTMLElement) {
      let boundary = element;
      let colors = borderColors(boundary);
      // Disclosures paint their boundary on the enclosing details element.
      if (!colors.size && element.matches('details > summary')) {
        boundary = element.parentElement!;
        colors = borderColors(boundary);
      }
      const fill = background(boundary);
      const adjacent = new Set([background(boundary.parentElement)]);
      if (colors.size) adjacent.add(fill);
      else colors.add(fill);
      const selector = boundary.classList[0]
        ? `.${boundary.classList[0]}`
        : boundary.localName;
      for (const foreground of colors)
        for (const surface of adjacent)
          pairs.push({
            selector,
            foreground,
            background: surface,
            role: 'required-graphic',
          });
    }
    for (const element of document.querySelectorAll<HTMLElement>(
      spec.controls,
    )) {
      if (!element.checkVisibility()) continue;
      const rect = element.getBoundingClientRect();
      if (rect.width < 44 || rect.height < 44) problems.push('small-target');
      if (rect.left < 0 || rect.right > innerWidth + 1)
        problems.push('control-overflow');
      measureBoundary(element);
    }
    return { problems, pairs };
  }, input);
  const contrast = pairs.map((pair) => {
    const { role, foreground, background } = pair;
    if (role === 'unknown') problems.push('contrast-role-unknown');
    // Still flag unreadable off-token copy without assuming a caption.
    const floor = contrastFloor(role === 'unknown' ? 'text' : role);
    const ratio = contrastRatio(foreground, background);
    if (!meetsFloor(ratio, floor)) problems.push('contrast');
    return { ...pair, floor, ratio };
  });
  return { problems: [...new Set(problems)], contrast };
}

export function restingControls(page: Page) {
  return page.locator(
    '.mounted-opening :is(button,summary,a[href],input,select,textarea,[role="button"]):visible:not(:disabled,[aria-disabled="true"])',
  );
}

export async function mapView(page: Page) {
  return page.evaluate(() => {
    const map = (globalThis as unknown as { eiiMap: import('maplibre-gl').Map })
      .eiiMap;
    const center = map.getCenter();
    return {
      lon: center.lng,
      lat: center.lat,
      zoom: map.getZoom(),
      bearing: map.getBearing(),
      pitch: map.getPitch(),
    };
  });
}

export async function openingReport(page: Page): Promise<AuditReport> {
  return auditReport(page, OPENING_SPEC);
}

export async function openingProblems(page: Page): Promise<string[]> {
  return (await openingReport(page)).problems;
}
