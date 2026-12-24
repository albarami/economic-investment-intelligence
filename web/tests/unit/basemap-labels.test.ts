// @vitest-environment jsdom
/**
 * R1-LABELS: the open map asks only for served glyph stacks, labels in the
 * interface language only and takes every colour from the map tokens
 * (document 11 DES-53, DES-55, DES-56 and the label tier table).
 */
import { readFileSync } from 'node:fs';
import { layers, namedFlavor } from '@protomaps/basemaps';
import type { LayerSpecification, StyleSpecification } from 'maplibre-gl';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { GLYPH_STACKS } from '../../src/api/glyphs';
import {
  ALLOWED_NAME_FIELDS,
  KEPT_LABEL_LAYERS,
  MAP_TOKENS,
  extractStyle,
  readsForbiddenField,
} from '../../src/stage/basemap';
import { contrastRatio, luminance } from '../support/contrast';

const EXTRACT = '/tiles/basemap.pmtiles';
const THEMES = ['dark', 'light'] as const;
const LANGUAGES = ['en', 'ar'] as const;
const TOKENS_CSS = readFileSync('src/styles/tokens.css', 'utf8');
const COLOUR = /^(#|rgb|hsl)/;

type Theme = (typeof THEMES)[number];
type Bag = Record<string, unknown>;

function mountTokens(css: string = TOKENS_CSS): void {
  const sheet = document.createElement('style');
  sheet.textContent = css;
  document.head.append(sheet);
}

/** The token values of one theme, read from the token file itself. */
function fileTokens(theme: Theme): Record<string, string> {
  const block = new RegExp(`\\[data-theme='${theme}'\\] \\{([^}]*)\\}`).exec(
    TOKENS_CSS,
  );
  const found: Record<string, string> = {};
  for (const match of (block?.[1] ?? '').matchAll(
    /(--eii-map-[a-z0-9-]+): (#[0-9a-f]{6});/g,
  )) {
    found[match[1]!] = match[2]!;
  }
  return found;
}

/** The token file with one map token of one theme removed, the other kept. */
function withoutToken(theme: Theme, token: string): string {
  const block = new RegExp(`\\[data-theme='${theme}'\\] \\{[^}]*\\}`).exec(
    TOKENS_CSS,
  )?.[0];
  const cut = block?.replace(new RegExp(`\\s*${token}: #[0-9a-f]{6};`), '');
  if (!block || !cut || cut === block) throw new Error(`no ${token}`);
  const css = TOKENS_CSS.replace(block, cut);
  expect(css.split(`${token}:`)).toHaveLength(2);
  return css;
}

/** The rules inside one @media block of the token file, as if it applied. */
function mediaRules(query: string): string {
  const open = TOKENS_CSS.indexOf('{', TOKENS_CSS.indexOf(`@media ${query} {`));
  let depth = 0;
  for (let at = open; open >= 0 && at < TOKENS_CSS.length; at += 1) {
    if (TOKENS_CSS[at] === '{') depth += 1;
    if (TOKENS_CSS[at] === '}' && --depth === 0)
      return TOKENS_CSS.slice(open + 1, at);
  }
  throw new Error(`no media block ${query}`);
}

function textSize(style: StyleSpecification, id: string): unknown {
  return (layerOf(style, id).layout as Bag)['text-size'];
}

function build(theme: Theme, language: 'en' | 'ar'): StyleSpecification {
  return extractStyle({ theme, language, extractUrl: EXTRACT });
}

function each(run: (style: StyleSpecification, theme: Theme) => void): void {
  for (const theme of THEMES) {
    for (const language of LANGUAGES) run(build(theme, language), theme);
  }
}

function layerOf(style: StyleSpecification, id: string): Bag {
  const layer = style.layers.find((item) => item.id === id);
  if (!layer) throw new Error(`layer ${id} is absent`);
  return layer as unknown as Bag;
}

function symbols(style: StyleSpecification): Bag[] {
  return style.layers.filter(
    (layer) => layer.type === 'symbol',
  ) as unknown as Bag[];
}

/** Every `text-font` value of a style, in layouts and inside expressions. */
function* fontValues(value: unknown): Generator<unknown> {
  if (Array.isArray(value)) {
    for (const item of value) yield* fontValues(item);
  } else if (value !== null && typeof value === 'object') {
    for (const [key, inner] of Object.entries(value)) {
      if (key === 'text-font') yield inner;
      else yield* fontValues(inner);
    }
  }
}

/** A stack list is a plain array of names; anything else is not resolved. */
function fontViolations(style: StyleSpecification): string[] {
  const bad: string[] = [];
  for (const layer of style.layers) {
    for (const fonts of fontValues(layer)) {
      const names = Array.isArray(fonts) ? fonts : [fonts];
      for (const name of names) {
        if (!(GLYPH_STACKS as readonly unknown[]).includes(name))
          bad.push(`${layer.id}: ${JSON.stringify(name)}`);
      }
    }
  }
  return bad;
}

function* colours(value: unknown): Generator<string> {
  if (typeof value === 'string') {
    if (COLOUR.test(value)) yield value.toLowerCase();
  } else if (Array.isArray(value)) {
    for (const item of value) yield* colours(item);
  }
}

function paintColours(style: StyleSpecification): Map<string, string[]> {
  const seen = new Map<string, string[]>();
  for (const layer of style.layers) {
    const paint = (layer as unknown as Bag).paint as Bag | undefined;
    seen.set(layer.id, [...colours(Object.values(paint ?? {}))]);
  }
  return seen;
}

beforeEach(() => {
  vi.stubGlobal('location', { origin: 'http://map.test' });
});

afterEach(() => {
  document.head.replaceChildren();
  document.documentElement.removeAttribute('data-theme');
  document.documentElement.removeAttribute('lang');
  for (const left of document.documentElement.querySelectorAll('span'))
    left.remove();
  vi.unstubAllGlobals();
});

describe('glyph stacks (S3-T27, DES-56)', () => {
  it('asks only for stacks the release serves, in both themes and languages', () => {
    mountTokens();
    each((style) => {
      expect(symbols(style).length).toBeGreaterThan(0);
      for (const layer of symbols(style)) {
        expect((layer.layout as Bag)['text-font']).toEqual([...GLYPH_STACKS]);
      }
      expect(fontViolations(style)).toEqual([]);
    });
  });

  it('fails a planted layer that asks for an unserved stack', () => {
    mountTokens();
    const style = build('dark', 'en');
    const planted = {
      id: 'planted_label',
      type: 'symbol',
      source: 'protomaps',
      'source-layer': 'places',
      layout: {
        'text-field': ['get', 'name'],
        'text-font': ['Noto Sans Regular'],
      },
    } as LayerSpecification;
    expect(
      fontViolations({ ...style, layers: [...style.layers, planted] }),
    ).toEqual(['planted_label: "Noto Sans Regular"']);
    const inField = {
      ...planted,
      layout: {
        'text-font': [...GLYPH_STACKS],
        'text-field': [
          'format',
          ['get', 'name'],
          { 'text-font': ['literal', ['Noto Sans Italic']] },
        ],
      },
    } as LayerSpecification;
    expect(
      fontViolations({ ...style, layers: [...style.layers, inField] }),
    ).toEqual([
      'planted_label: "literal"',
      'planted_label: ["Noto Sans Italic"]',
    ]);
  });
});

describe('label hierarchy and language (DES-55, DES-56)', () => {
  it('keeps only the closed label set, with no sea, country or numeric label', () => {
    mountTokens();
    each((style) => {
      expect(symbols(style).map((layer) => layer.id)).toEqual([
        'roads_labels_major',
        'places_subplace',
        'places_locality',
      ]);
      expect(symbols(style).map((layer) => layer.id)).toEqual([
        ...KEPT_LABEL_LAYERS,
      ]);
    });
  });

  it('reads the Arabic name only in Arabic and never the other script', () => {
    mountTokens();
    for (const theme of THEMES) {
      for (const layer of symbols(build(theme, 'ar'))) {
        expect((layer.layout as Bag)['text-field']).toEqual(['get', 'name:ar']);
      }
      for (const layer of symbols(build(theme, 'en'))) {
        const field = JSON.stringify((layer.layout as Bag)['text-field']);
        expect(field).toBe(
          JSON.stringify([
            'case',
            ['has', 'name:en'],
            ['get', 'name:en'],
            ['has', 'script'],
            '',
            ['coalesce', ['get', 'name'], ''],
          ]),
        );
        expect(field).not.toContain('name:ar');
      }
    }
  });

  it('refuses forbidden and non-string fields in label expressions', () => {
    const allowed = ['get', 'name:en'];
    const forbidden = ['get', 'synthetic_field'];
    expect(readsForbiddenField(allowed)).toBe(false);
    expect(readsForbiddenField(forbidden)).toBe(true);
    expect(readsForbiddenField(['get', null])).toBe(true);
    expect(readsForbiddenField(['coalesce', allowed, ''])).toBe(false);
    expect(readsForbiddenField(['coalesce', allowed, forbidden])).toBe(true);
  });

  it('reads only allow-listed name fields', () => {
    mountTokens();
    each((style) => {
      for (const layer of symbols(style)) {
        const text = JSON.stringify((layer.layout as Bag)['text-field']);
        for (const match of text.matchAll(/\["get","([^"]+)"\]/g)) {
          expect(ALLOWED_NAME_FIELDS as readonly string[]).toContain(match[1]);
        }
      }
    });
  });

  it('labels major roads from zoom 13 at the caption size in the secondary label colour', () => {
    mountTokens();
    each((style, theme) => {
      const roads = layerOf(style, 'roads_labels_major');
      expect(roads.minzoom).toBe(13);
      expect((roads.paint as Bag)['text-color']).toBe(
        fileTokens(theme)['--eii-map-label-2'],
      );
    });
    expect(
      (layerOf(build('dark', 'en'), 'roads_labels_major').layout as Bag)[
        'text-size'
      ],
    ).toBe(28);
    expect(
      (layerOf(build('dark', 'ar'), 'roads_labels_major').layout as Bag)[
        'text-size'
      ],
    ).toBe(31);
  });

  it('gives every label a 2 px land halo with no blur', () => {
    mountTokens();
    each((style, theme) => {
      for (const layer of symbols(style)) {
        const paint = layer.paint as Bag;
        expect(paint['text-halo-width']).toBe(2);
        expect(paint['text-halo-blur']).toBe(0);
        expect(paint['text-halo-color']).toBe(
          fileTokens(theme)['--eii-map-land'],
        );
      }
    });
  });

  it('draws no icon and never tracks or upper-cases Arabic', () => {
    mountTokens();
    each((style) => {
      for (const layer of symbols(style)) {
        expect(
          Object.keys(layer.layout as Bag).filter((key) =>
            key.startsWith('icon-'),
          ),
        ).toEqual([]);
      }
    });
    for (const layer of symbols(build('dark', 'ar'))) {
      expect(layer.layout as Bag).not.toHaveProperty('text-letter-spacing');
      expect(layer.layout as Bag).not.toHaveProperty('text-transform');
    }
    expect(
      layerOf(build('dark', 'en'), 'places_subplace').layout as Bag,
    ).toHaveProperty('text-transform', 'uppercase');
  });
});

describe('map tokens (DES-53)', () => {
  it('holds the document 11 values in the token file for both themes', () => {
    expect(fileTokens('dark')).toEqual({
      '--eii-map-land': '#1e2630',
      '--eii-map-water': '#121b24',
      '--eii-map-road-minor': '#27313d',
      '--eii-map-road-major': '#3a4757',
      '--eii-map-building': '#364252',
      '--eii-map-boundary': '#66758a',
      '--eii-map-label-1': '#d5dbe0',
      '--eii-map-label-2': '#a3aeba',
    });
    expect(fileTokens('light')).toEqual({
      '--eii-map-land': '#e4e1db',
      '--eii-map-water': '#c3ced6',
      '--eii-map-road-minor': '#d6d2ca',
      '--eii-map-road-major': '#c2beb5',
      '--eii-map-building': '#d3cfc7',
      '--eii-map-boundary': '#75716a',
      '--eii-map-label-1': '#22282f',
      '--eii-map-label-2': '#4e5660',
    });
    for (const theme of THEMES) {
      expect(Object.keys(fileTokens(theme)).sort()).toEqual(
        Object.values(MAP_TOKENS).sort(),
      );
    }
  });

  it('takes every colour of the style from the map tokens of its theme', () => {
    mountTokens();
    each((style, theme) => {
      const allowed = new Set(Object.values(fileTokens(theme)));
      for (const [id, found] of paintColours(style)) {
        for (const colour of found) {
          expect(allowed.has(colour), `layer ${id} paints ${colour}`).toBe(
            true,
          );
        }
      }
    });
  });

  it('paints land, water, roads, buildings and labels with their own tokens', () => {
    mountTokens();
    each((style, theme) => {
      const token = fileTokens(theme);
      const paint = (id: string) => layerOf(style, id).paint as Bag;
      expect(paint('background')['background-color']).toBe(
        token['--eii-map-water'],
      );
      expect(paint('earth')['fill-color']).toBe(token['--eii-map-land']);
      expect(paint('water')['fill-color']).toBe(token['--eii-map-water']);
      expect([
        ...new Set(colours(paint('landuse_park')['fill-color'])),
      ]).toEqual([token['--eii-map-land']]);
      expect(paint('buildings')['fill-color']).toBe(
        token['--eii-map-building'],
      );
      for (const id of ['roads_highway', 'roads_major', 'roads_link']) {
        expect(paint(id)['line-color']).toBe(token['--eii-map-boundary']);
      }
      expect([...colours(paint('roads_minor')['line-color'])]).toEqual([
        token['--eii-map-road-major'],
        token['--eii-map-road-major'],
      ]);
      expect(paint('roads_other')['line-color']).toBe(
        token['--eii-map-road-major'],
      );
      expect(paint('places_locality')['text-color']).toBe(
        token['--eii-map-label-1'],
      );
      expect(paint('places_subplace')['text-color']).toBe(
        token['--eii-map-label-1'],
      );
    });
  });

  it('draws a 1 px coastline and 1 px boundaries in the boundary token, above water and below roads', () => {
    mountTokens();
    each((style, theme) => {
      const boundary = fileTokens(theme)['--eii-map-boundary'];
      const ids = style.layers.map((layer) => layer.id);
      const coast = layerOf(style, 'coastline');
      expect(coast.type).toBe('line');
      expect(coast['source-layer']).toBe('earth');
      expect(coast.paint).toEqual({ 'line-color': boundary, 'line-width': 1 });
      expect(ids.indexOf('coastline')).toBeGreaterThan(
        ids.indexOf('water_river'),
      );
      expect(ids.indexOf('coastline')).toBeLessThan(ids.indexOf('roads_minor'));
      for (const id of ['boundaries_country', 'boundaries']) {
        const paint = layerOf(style, id).paint as Bag;
        expect(paint['line-color']).toBe(boundary);
        expect(paint['line-width']).toBe(1);
      }
    });
  });

  it('removes rail, land cover and point-of-interest layers', () => {
    mountTokens();
    each((style) => {
      const ids = style.layers.map((layer) => layer.id);
      for (const id of ['roads_rail', 'landcover', 'pois', 'roads_oneway']) {
        expect(ids).not.toContain(id);
      }
    });
  });

  it('keeps the flavour colours, never a mixture, when a map token is absent', () => {
    for (const theme of THEMES) {
      const flavour = namedFlavor(theme);
      const bare = build(theme, 'en');
      expect(bare.layers.map((layer) => layer.id)).not.toContain('landcover');
      expect((layerOf(bare, 'earth').paint as Bag)['fill-color']).toBe(
        flavour.earth,
      );
      expect((layerOf(bare, 'roads_major').paint as Bag)['line-color']).toBe(
        flavour.major,
      );
    }
    mountTokens(
      TOKENS_CSS.replaceAll('--eii-map-road-major', '--eii-map-absent'),
    );
    const partial = build('dark', 'en');
    expect((layerOf(partial, 'earth').paint as Bag)['fill-color']).toBe(
      namedFlavor('dark').earth,
    );
    expect(fontViolations(partial)).toEqual([]);
  });
});

describe('token probe isolation (R1-LABELS.rv1 F2)', () => {
  const OPPOSITE = [
    { requested: 'dark', root: 'light' },
    { requested: 'light', root: 'dark' },
  ] as const;

  for (const { requested, root } of OPPOSITE) {
    it(`keeps the whole package palette when the ${requested} theme lacks one token under a ${root} root`, () => {
      const packaged = paintColours(build(requested, 'en'));
      mountTokens(withoutToken(requested, '--eii-map-road-major'));
      document.documentElement.dataset.theme = root;
      const style = build(requested, 'en');
      expect(paintColours(style)).toEqual(packaged);
      expect(
        (layerOf(style, 'roads_minor').paint as Bag)['line-color'],
      ).toEqual(
        (
          layerOf(
            { ...style, layers: layers('protomaps', namedFlavor(requested)) },
            'roads_minor',
          ).paint as Bag
        )['line-color'],
      );
      expect(document.documentElement.querySelectorAll('span')).toHaveLength(0);
    });
  }

  it("reads the requested theme whole under the other theme's root", () => {
    mountTokens();
    for (const { requested, root } of OPPOSITE) {
      document.documentElement.dataset.theme = root;
      const style = build(requested, 'en');
      expect((layerOf(style, 'earth').paint as Bag)['fill-color']).toBe(
        fileTokens(requested)['--eii-map-land'],
      );
      expect(document.documentElement.querySelectorAll('span')).toHaveLength(0);
    }
  });

  it("never hands a language the other language's size", () => {
    const packaged = textSize(build('dark', 'ar'), 'places_locality');
    mountTokens(TOKENS_CSS.replaceAll(':lang(ar)', ':lang(tlh)'));
    document.documentElement.lang = 'en';
    const style = build('dark', 'ar');
    expect(textSize(style, 'places_locality')).toEqual(packaged);
    expect(textSize(style, 'places_locality')).not.toBe(28);
  });

  it('removes the probe and its wrapper when the read throws', () => {
    mountTokens();
    vi.stubGlobal('getComputedStyle', () => {
      throw new Error('planted_read_failure');
    });
    expect(() => build('dark', 'en')).toThrow('planted_read_failure');
    expect(document.documentElement.querySelectorAll('span')).toHaveLength(0);
  });
});

describe('label sizes by role (DES-27, DES-28; R1-LABELS.rv1 F3)', () => {
  const PLACES = ['places_locality', 'places_subplace'] as const;
  const SCALES = [
    { name: 'wall', css: '', en: 28, ar: 31, floor: 28 },
    {
      name: 'laptop',
      query: 'not all and (min-width: 1600px)',
      en: 14,
      ar: 16,
      floor: 14,
    },
    { name: 'wide', query: '(min-width: 1600px)', en: 14, ar: 16, floor: 14 },
    { name: 'tablet', query: '(max-width: 1199px)', en: 14, ar: 16, floor: 14 },
  ] as const;

  for (const scale of SCALES) {
    it(`sets places and roads at the ${scale.name} sizes in both languages and themes`, () => {
      mountTokens(
        TOKENS_CSS + ('query' in scale ? mediaRules(scale.query) : scale.css),
      );
      for (const theme of THEMES) {
        for (const language of LANGUAGES) {
          const style = build(theme, language);
          for (const id of [...PLACES, 'roads_labels_major']) {
            expect(textSize(style, id), `${id} ${language}`).toBe(
              scale[language],
            );
          }
        }
      }
      expect(scale.en).toBeGreaterThanOrEqual(scale.floor);
      expect(scale.ar).toBeGreaterThanOrEqual(scale.en);
    });
  }

  it('reads the label token for places and the caption token for roads', () => {
    mountTokens(
      TOKENS_CSS +
        ':lang(en) { --eii-type-label: 500 30px/36px sans-serif; }' +
        ':lang(ar) { --eii-type-label: 500 34px/54px sans-serif; }',
    );
    for (const theme of THEMES) {
      const en = build(theme, 'en');
      const ar = build(theme, 'ar');
      for (const id of PLACES) {
        expect(textSize(en, id)).toBe(30);
        expect(textSize(ar, id)).toBe(34);
      }
      expect(textSize(en, 'roads_labels_major')).toBe(28);
      expect(textSize(ar, 'roads_labels_major')).toBe(31);
    }
  });

  it('keeps the package size of a role whose token gives no pixel size', () => {
    const packaged = build('dark', 'en');
    mountTokens(TOKENS_CSS.replaceAll('--eii-type-label', '--eii-type-absent'));
    const style = build('dark', 'en');
    for (const id of PLACES) {
      expect(textSize(style, id)).toEqual(textSize(packaged, id));
    }
    expect(textSize(style, 'roads_labels_major')).toBe(28);
  });
});

describe('road contrast against land (DES-15 formula)', () => {
  it('computes known ratios and refuses a colour that is not hex', () => {
    expect(contrastRatio('#000000', '#ffffff')).toBeCloseTo(21, 5);
    expect(contrastRatio('#1e2630', '#1e2630')).toBe(1);
    expect(contrastRatio('#ffffff', '#000000')).toBe(
      contrastRatio('#000000', '#ffffff'),
    );
    expect(luminance('#ffffff')).toBeCloseTo(1, 5);
    // Document 11 section 4.2 states 3.26:1 for the dark boundary on land.
    expect(contrastRatio('#66758a', '#1e2630').toFixed(2)).toBe('3.26');
    expect(() => contrastRatio('rgb(0,0,0)', '#ffffff')).toThrow(
      'contrast_colour_not_hex: rgb(0,0,0)',
    );
  });

  it('keeps the major road class at 3:1 or more on land in both themes', () => {
    mountTokens();
    const ratios: Record<string, string> = {};
    for (const theme of THEMES) {
      const style = build(theme, 'en');
      const land = (layerOf(style, 'earth').paint as Bag)[
        'fill-color'
      ] as string;
      const major = (layerOf(style, 'roads_major').paint as Bag)[
        'line-color'
      ] as string;
      const minor = (layerOf(style, 'roads_other').paint as Bag)[
        'line-color'
      ] as string;
      expect(contrastRatio(major, land)).toBeGreaterThanOrEqual(3);
      expect(contrastRatio(minor, land)).toBeGreaterThan(1);
      ratios[`${theme} major`] = contrastRatio(major, land).toFixed(2);
      ratios[`${theme} minor`] = contrastRatio(minor, land).toFixed(2);
      ratios[`${theme} unused road-minor token`] = contrastRatio(
        fileTokens(theme)['--eii-map-road-minor']!,
        land,
      ).toFixed(2);
    }
    expect(ratios).toEqual({
      'dark major': '3.26',
      'dark minor': '1.61',
      'dark unused road-minor token': '1.16',
      'light major': '3.72',
      'light minor': '1.42',
      'light unused road-minor token': '1.16',
    });
  });
});
