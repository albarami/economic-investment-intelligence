// @vitest-environment jsdom
/**
 * S3-T16, decision 0225: a building takes its colour from the token
 * `--eii-map-building`, at 0.9 opacity, under a material that keeps three
 * quarters of it in the even light. Invented buildings SYN-B-* only.
 */
import fs from 'node:fs';
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest';

import { extractStyle } from '../../src/stage/basemap';
import {
  buildingLayers,
  readBuildingHeights,
  shadowSelection,
  type ShadowView,
} from '../../src/stage/buildings3d';
import { boundaryColor } from '../../src/stage/layers/ramp';
import { heightsBody } from '../fixtures/building-heights';

const THEMES = ['dark', 'light'] as const;
const VIEW: ShadowView = {
  centre: [51.5015, 25.30025],
  bounds: [51.49, 25.29, 51.51, 25.31],
};
const css = fs.readFileSync('src/styles/tokens.css', 'utf8');
const design = fs.readFileSync('../docs/11_DESIGN_DIRECTION.md', 'utf8');

/** The value of one map token in one theme block of the token file. */
function fileToken(theme: (typeof THEMES)[number], name: string): string {
  const block = css.split(`[data-theme='${theme}'] {`)[1]!.split('}')[0]!;
  return new RegExp(`--eii-map-${name}: (#[0-9a-f]{6});`).exec(block)![1]!;
}

function bytes(hex: string): number[] {
  return [1, 3, 5].map((at) => Number.parseInt(hex.slice(at, at + 2), 16));
}

/** The dark and light values of the token's row in document 11, section 4.1. */
function documentValues(): string[] {
  const row = design
    .split('\n')
    .find((line) => line.startsWith('| `--eii-map-building` |'))!;
  return [...row.matchAll(/`(#[0-9A-Fa-f]{6})`/g)].map((match) =>
    match[1]!.toLowerCase(),
  );
}

function layers() {
  const read = readBuildingHeights(heightsBody());
  if (!read.ok) throw new Error(read.reason);
  const rows = read.read.buildings;
  return buildingLayers(rows, shadowSelection(rows, VIEW, 2));
}

const sheet = document.createElement('style');
beforeAll(() => {
  sheet.textContent = css;
  document.head.append(sheet);
});
afterAll(() => sheet.remove());
afterEach(() => document.documentElement.removeAttribute('style'));

describe('the colour of a building (DES-57, decision 0225)', () => {
  it.each(THEMES)(
    'both building layers take the token of the %s theme and not the boundary colour, at 0.9 opacity',
    (theme) => {
      const style = document.documentElement.style;
      style.setProperty('--eii-map-building', fileToken(theme, 'building'));
      style.setProperty('--eii-map-boundary', fileToken(theme, 'boundary'));
      const drawn = layers();
      expect(drawn).toHaveLength(2);
      for (const layer of drawn) {
        expect(layer.props.getFillColor, 'building_colour_source').toEqual([
          ...bytes(fileToken(theme, 'building')),
          255,
        ]);
        expect(layer.props.getFillColor).not.toEqual(boundaryColor());
        expect(layer.props.opacity, 'building_opacity').toBe(0.9);
      }
    },
  );

  it('without the token on the page a building takes the dark value of document 11', () => {
    const [dark, light] = documentValues();
    expect(dark).toBe(fileToken('dark', 'building'));
    expect(light).toBe(fileToken('light', 'building'));
    sheet.remove();
    try {
      for (const layer of layers())
        expect(layer.props.getFillColor, 'building_fallback').toEqual([
          ...bytes(dark!),
          255,
        ]);
    } finally {
      document.head.append(sheet);
    }
  });

  it('no channel of the token is above 235 in either theme (DES-16)', () => {
    for (const theme of THEMES)
      for (const channel of bytes(fileToken(theme, 'building')))
        expect(channel, `DES-16 ${theme}`).toBeLessThanOrEqual(235);
  });

  it('a building keeps three quarters of its colour in the even light and shines nowhere', () => {
    for (const layer of layers())
      expect(
        (layer.props as unknown as { material: unknown }).material,
        'building_material',
      ).toEqual({
        ambient: 0.75,
        diffuse: 0.45,
        shininess: 1,
        specularColor: [0, 0, 0],
      });
  });

  it.each(THEMES)(
    'the flat footprints of the %s basemap are filled in the same token at 0.9 opacity',
    (theme) => {
      const style = extractStyle({
        theme,
        language: 'en',
        extractUrl: '/SYN-map.pmtiles',
      });
      const flat = style.layers.find((layer) => layer.id === 'buildings')!;
      expect(flat.type).toBe('fill');
      expect(flat.paint, 'flat_footprint_paint').toEqual({
        'fill-color': fileToken(theme, 'building'),
        'fill-opacity': 0.9,
      });
    },
  );
});
