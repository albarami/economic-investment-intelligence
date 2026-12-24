/**
 * Theme style, local pmtiles source, name-field allow-list, flat buildings.
 * The map is never mirrored.
 */
import { layers, namedFlavor, type Flavor } from '@protomaps/basemaps';
import type {
  ExpressionSpecification,
  LayerSpecification,
  StyleSpecification,
  SymbolLayerSpecification,
} from 'maplibre-gl';

import { GLYPH_STACKS } from '../api/glyphs';

export const ALLOWED_NAME_FIELDS = [
  'name',
  'name:en',
  'name:ar',
  'name:latin',
  'name:nonlatin',
  'label',
] as const;

const NUMERIC_LABEL = /address|housenumber|shield|pois|poi/;

/** The basemap's own labels that stay (document 11 DES-55, DES-56, tier 4). */
export const KEPT_LABEL_LAYERS = [
  'roads_labels_major',
  'places_subplace',
  'places_locality',
] as const;

const MAJOR_ROAD_LABELS = 'roads_labels_major';
const MAJOR_ROAD_LABEL_ZOOM = 13;
const HALO_PX = 2;
const LINE_PX = 1;
/** The coastline sits on the water and under the roads. */
const COAST_AFTER = 'water_river';

/** Rail is not in the DES-53 draw list, and it would cut the road lines. */
const UNDRAWN = /^roads_rail$/;

/** The map tokens of document 11 section 4.1, by role. */
export const MAP_TOKENS = {
  land: '--eii-map-land',
  water: '--eii-map-water',
  roadMinor: '--eii-map-road-minor',
  roadMajor: '--eii-map-road-major',
  building: '--eii-map-building',
  boundary: '--eii-map-boundary',
  label1: '--eii-map-label-1',
  label2: '--eii-map-label-2',
} as const;

type MapTokens = Record<keyof typeof MAP_TOKENS, string>;

const HEX_COLOUR = /^#[0-9a-f]{6}$/i;
/** Road names take the caption size, place names the label size (DES-27). */
const TYPE_TOKENS = {
  captionPx: '--eii-type-caption',
  labelPx: '--eii-type-label',
} as const;
const PX = /(\d+(?:\.\d+)?)px/;
/**
 * What the probe's wrapper declares for every token it reads: never a colour
 * and never a size, so a token the requested theme or language leaves out
 * reads as withheld instead of inheriting the page's other theme.
 */
const WITHHELD = 'withheld';

type TypeSizes = Record<keyof typeof TYPE_TOKENS, number | null>;

interface Themed extends TypeSizes {
  tokens: MapTokens | null;
}

export interface BasemapRequest {
  theme: 'dark' | 'light';
  language: 'en' | 'ar';
  extractUrl: string | null;
}

function flavorName(theme: 'dark' | 'light'): string {
  return theme === 'light' ? 'light' : 'dark';
}

function isNumericLabel(layer: LayerSpecification): boolean {
  return NUMERIC_LABEL.test(layer.id);
}

export function readsForbiddenField(value: unknown): boolean {
  if (!Array.isArray(value)) return false;
  if (value[0] === 'get') {
    const field = value[1];
    if (typeof field !== 'string') return true;
    return !ALLOWED_NAME_FIELDS.includes(
      field as (typeof ALLOWED_NAME_FIELDS)[number],
    );
  }
  return value.some((item) => readsForbiddenField(item));
}

/**
 * Reads the tokens of the requested theme and language from the token sheet
 * through a hidden probe that carries both, so a root attribute that an
 * effect has not yet written cannot hand back the other theme. The probe
 * sits in a wrapper that withholds every token it reads, so nothing is
 * inherited from the page. One absent or non-hex map token withholds them
 * all: the flavour is never half restyled.
 */
function readTheme(request: BasemapRequest): Themed {
  if (typeof document === 'undefined')
    return { tokens: null, captionPx: null, labelPx: null };
  const wrapper = document.createElement('span');
  const probe = document.createElement('span');
  wrapper.hidden = true;
  for (const token of [
    ...Object.values(MAP_TOKENS),
    ...Object.values(TYPE_TOKENS),
  ]) {
    wrapper.style.setProperty(token, WITHHELD);
  }
  probe.dataset.theme = request.theme;
  probe.lang = request.language;
  wrapper.append(probe);
  document.documentElement.append(wrapper);
  try {
    const sheet = getComputedStyle(probe);
    const read = (token: string) => sheet.getPropertyValue(token).trim();
    const px = (token: string) => {
      const size = PX.exec(read(token))?.[1];
      return size === undefined ? null : Number(size);
    };
    const found = Object.entries(MAP_TOKENS).map(
      ([role, token]) => [role, read(token).toLowerCase()] as const,
    );
    return {
      tokens: found.every(([, colour]) => HEX_COLOUR.test(colour))
        ? (Object.fromEntries(found) as MapTokens)
        : null,
      captionPx: px(TYPE_TOKENS.captionPx),
      labelPx: px(TYPE_TOKENS.labelPx),
    };
  } finally {
    probe.remove();
    wrapper.remove();
  }
}

/**
 * The token for one colour key of the flavour (DES-53: every colour).
 * The major road class takes the boundary token: document 11's road pair
 * stays under 3:1 on land (OPEN_ITEMS, R1-LABELS assumption).
 */
function tokenFor(key: string, tokens: MapTokens): string {
  if (key.endsWith('_halo') || key.includes('casing')) return tokens.land;
  if (key.startsWith('roads_label')) return tokens.label2;
  if (key.endsWith('_label')) return tokens.label1;
  if (/(^|_)(highway|major|link)$/.test(key)) return tokens.boundary;
  if (/(^|_)(minor|minor_[ab]|minor_service|other)$/.test(key))
    return tokens.roadMajor;
  if (key === 'buildings') return tokens.building;
  if (key === 'boundaries') return tokens.boundary;
  if (key === 'water' || key === 'background') return tokens.water;
  return tokens.land;
}

function themedFlavor(
  theme: 'dark' | 'light',
  tokens: MapTokens | null,
): Flavor {
  const { pois, landcover, ...base } = namedFlavor(flavorName(theme));
  void pois;
  void landcover;
  if (tokens === null) return base;
  const painted = Object.keys(base).map((key) => [key, tokenFor(key, tokens)]);
  return Object.fromEntries(painted) as unknown as Flavor;
}

/** The name in the interface language only; never the other script (DES-56). */
function nameField(language: 'en' | 'ar'): ExpressionSpecification {
  if (language === 'ar') return ['get', 'name:ar'];
  return [
    'case',
    ['has', 'name:en'],
    ['get', 'name:en'],
    ['has', 'script'],
    '',
    ['coalesce', ['get', 'name'], ''],
  ];
}

/**
 * One kept label: served stack, interface language, 2 px halo, no icon, and
 * the token size of its role in that language (DES-27, DES-28).
 */
function label(
  layer: SymbolLayerSpecification,
  language: 'en' | 'ar',
  sizes: TypeSizes,
): SymbolLayerSpecification {
  const road = layer.id === MAJOR_ROAD_LABELS;
  const sizePx = road ? sizes.captionPx : sizes.labelPx;
  const kept = Object.entries(layer.layout ?? {}).filter(
    ([key]) =>
      !key.startsWith('icon-') &&
      !(language === 'ar' && /^text-(letter-spacing|transform)$/.test(key)),
  );
  const layout = {
    ...Object.fromEntries(kept),
    ...(sizePx !== null ? { 'text-size': sizePx } : {}),
    'text-font': [...GLYPH_STACKS],
    'text-field': nameField(language),
  } as SymbolLayerSpecification['layout'];
  return {
    ...layer,
    ...(road ? { minzoom: MAJOR_ROAD_LABEL_ZOOM } : {}),
    layout,
    paint: { ...layer.paint, 'text-halo-width': HALO_PX, 'text-halo-blur': 0 },
  };
}

function hairline(layer: LayerSpecification): LayerSpecification {
  if (layer.type !== 'line' || !layer.id.startsWith('boundaries')) return layer;
  return { ...layer, paint: { ...layer.paint, 'line-width': LINE_PX } };
}

/** DES-53: a 1 px coastline in the boundary colour, on the land outline. */
function coastline(colour: string): LayerSpecification {
  return {
    id: 'coastline',
    type: 'line',
    source: 'protomaps',
    'source-layer': 'earth',
    filter: ['==', ['geometry-type'], 'Polygon'],
    paint: { 'line-color': colour, 'line-width': LINE_PX },
  };
}

function flatten(
  layer: LayerSpecification,
  building: string,
): LayerSpecification {
  if (layer.type !== 'fill-extrusion') return layer;
  return {
    id: layer.id,
    type: 'fill',
    source: layer.source,
    'source-layer': layer['source-layer'],
    paint: { 'fill-color': building },
  };
}

/** DES-57: the flat footprints take the building token at this opacity. */
const BUILDING_FILL = 'buildings';
const BUILDING_OPACITY = 0.9;

function footprints(layer: LayerSpecification): LayerSpecification {
  if (layer.id !== BUILDING_FILL || layer.type !== 'fill') return layer;
  return {
    ...layer,
    paint: { ...layer.paint, 'fill-opacity': BUILDING_OPACITY },
  };
}

function keep(
  source: LayerSpecification,
  building: string,
  language: 'en' | 'ar',
  sizes: TypeSizes,
): LayerSpecification | null {
  if (isNumericLabel(source) || UNDRAWN.test(source.id)) return null;
  if (source.type !== 'symbol')
    return footprints(flatten(hairline(source), building));
  if (!(KEPT_LABEL_LAYERS as readonly string[]).includes(source.id))
    return null;
  const layer = label(source, language, sizes);
  if (readsForbiddenField(layer.layout?.['text-field'])) return null;
  return layer;
}

export function plainStyle(theme: 'dark' | 'light'): StyleSpecification {
  const flavor: Flavor = namedFlavor(flavorName(theme));
  return {
    version: 8,
    sources: {},
    layers: [
      {
        id: 'sea',
        type: 'background',
        paint: { 'background-color': flavor.water },
      },
      {
        id: 'land',
        type: 'background',
        paint: { 'background-color': flavor.earth },
      },
    ],
  };
}

function localTiles(extractUrl: string): string {
  const scheme = 'pmtiles:';
  const mark = '/' + '/';
  return scheme + mark + extractUrl;
}

export const GLYPH_TEMPLATE = '/fonts/{fontstack}/{range}.pbf';

function glyphTemplate(): string {
  const origin = globalThis.location?.origin;
  if (typeof origin !== 'string' || origin.length === 0) {
    throw new Error('glyph template needs a page origin');
  }
  return origin + GLYPH_TEMPLATE;
}

export function extractStyle(request: BasemapRequest): StyleSpecification {
  if (request.extractUrl === null) return plainStyle(request.theme);
  const themed = readTheme(request);
  const flavor = themedFlavor(request.theme, themed.tokens);
  const lang = request.language === 'ar' ? 'ar' : 'en';
  const built = layers('protomaps', flavor, { lang }).flatMap((layer) => {
    const next = keep(layer, flavor.buildings, lang, themed);
    if (!next) return [];
    return layer.id === COAST_AFTER
      ? [next, coastline(flavor.boundaries)]
      : [next];
  });
  return {
    version: 8,
    glyphs: glyphTemplate(),
    sources: {
      protomaps: {
        type: 'vector',
        url: localTiles(request.extractUrl),
      },
    },
    layers: built,
  };
}
