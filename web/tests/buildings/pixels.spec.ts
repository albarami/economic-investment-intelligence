/**
 * The pixels of the buildings through the production style, hook, overlay and
 * clock (S3-T16, decision 0225): their own colour at midnight, midday and
 * dusk in both themes and at both sizes, flat below zoom 14, only the
 * buildings in view, and the zone colours unchanged under buildings; and the
 * mark of an open layer above the roof over it, with its edge (S3-T10).
 * No stored picture: every bound is read from the captured pixels.
 */
import { test, expect } from '@playwright/test';
import fs from 'node:fs';

import { contrastRatio, luminance } from '../support/contrast';
import {
  above,
  ADDRESS,
  at,
  COVERED,
  FAR,
  FLAT,
  HOUSE,
  NEAR_ADDRESS,
  roofOf,
  SHADED,
  street,
  wallOf,
  ZONES,
  ZONE_VIEW,
} from './geometry';
import {
  buildScene,
  bytes,
  capture,
  HOURS,
  openScene,
  report,
  SIZES,
  type Points,
} from './support';

let dist = '';
test.beforeAll(() => {
  dist = buildScene();
});
test.afterAll(() => {
  if (dist) fs.rmSync(dist, { recursive: true, force: true });
});

const two = (value: number) => Math.round(value * 100) / 100;
/** Pixels read on each side of the middle of a mark; the roof lies at the end. */
const MARK_REACH = 8;
/** Where the edge of a mark of four pixels can fall, in pixels from its middle. */
const EDGE_STEPS = [2, 3, 4, 5, 6];
const LAND: [number, number, number] = [...at(-10, -70), 0];
/** The low roof six metres east of its edge to the tower, inside its shadow. */
const SHADED_ROOF: [number, number, number] = [
  ...at(SHADED.east + 6, SHADED.north + 25),
  SHADED.height ?? 0,
];

/**
 * While the sun is up it still lights the wall turned to it more than the
 * wall turned away, the tower casts its shadow on the low roof, and at midday
 * a roof is lighter than by night.
 */
function sunIsSeen(
  hour: string,
  faces: Record<'roof' | 'wallToSun' | 'wallAway' | 'shaded', string>,
  roofBesideTheShade: string,
  roofByNight: string,
): void {
  expect
    .soft(
      luminance(faces.wallToSun) > luminance(faces.wallAway),
      `${hour}_sun_on_the_wall_turned_to_it`,
    )
    .toBe(true);
  expect
    .soft(
      luminance(faces.shaded) < luminance(roofBesideTheShade),
      `${hour}_low_roof_in_the_shadow_of_the_tower`,
    )
    .toBe(true);
  if (hour === 'midday')
    expect
      .soft(
        luminance(faces.roof) > luminance(roofByNight),
        'midday_roof_lit_by_the_sun',
      )
      .toBe(true);
}

for (const theme of ['dark', 'light'] as const) {
  for (const size of ['desktop', 'phone'] as const) {
    test(`${theme} ${size}: a building keeps its colour and is seen at midnight, midday and dusk`, async ({
      page,
    }) => {
      await page.setViewportSize(SIZES[size]);
      await openScene(page, dist, `theme=${theme}`);
      const scene = await page.evaluate(
        () => globalThis.buildingsScene.colours,
      );
      const token = bytes(scene.token);
      let roofByNight = '';
      for (const [hour, fraction] of HOURS) {
        const west = await capture(page, street(45), fraction, {
          roof: roofOf(HOUSE),
          wallToSun: wallOf(HOUSE, 'west'),
          flat: roofOf(FLAT),
          land: LAND,
        });
        const east = await capture(page, street(315), fraction, {
          roof: roofOf(HOUSE),
          wallAway: wallOf(HOUSE, 'east'),
          shaded: SHADED_ROOF,
        });
        const faces = {
          roof: west.colours.roof!,
          wallToSun: west.colours.wallToSun!,
          wallAway: east.colours.wallAway!,
          shaded: east.colours.shaded!,
        };
        const flat = west.colours.flat!;
        const land = west.colours.land!;
        report('pixels', {
          theme,
          size,
          hour,
          token: scene.token,
          ...faces,
          flat,
          land,
          roofLand: two(contrastRatio(faces.roof, land)),
          wallToSunRoof: two(contrastRatio(faces.wallToSun, faces.roof)),
          wallAwayRoof: two(contrastRatio(faces.wallAway, east.colours.roof!)),
          flatLand: two(contrastRatio(flat, land)),
          nameOnFlat: two(contrastRatio(scene.label, flat)),
          nameOnHalo: two(contrastRatio(scene.label, scene.halo)),
        });
        for (const [face, colour] of Object.entries(faces))
          expect
            .soft(
              bytes(colour).filter((value, at) => value < token[at]! / 2),
              `${hour}_${face}_below_half_of_the_token`,
            )
            .toEqual([]);
        expect
          .soft(contrastRatio(faces.roof, land), `${hour}_roof_against_land`)
          .toBeGreaterThanOrEqual(3);
        expect
          .soft(
            contrastRatio(faces.wallToSun, faces.roof),
            `${hour}_wall_to_the_sun_against_its_roof`,
          )
          .toBeGreaterThanOrEqual(1.2);
        expect
          .soft(
            contrastRatio(faces.wallAway, east.colours.roof!),
            `${hour}_wall_away_against_its_roof`,
          )
          .toBeGreaterThanOrEqual(1.2);
        expect
          .soft(contrastRatio(flat, land), `${hour}_flat_footprint_on_land`)
          .toBeGreaterThanOrEqual(1.5);
        // DES-53: a quiet map has no white block in dark.
        if (theme === 'dark')
          expect
            .soft(Math.max(...bytes(faces.roof)), `${hour}_roof_no_white_block`)
            .toBeLessThanOrEqual(235);
        if (fraction === 0) roofByNight = faces.roof;
        else sunIsSeen(hour, faces, east.colours.roof!, roofByNight);
      }
    });
  }

  test(`${theme}: guide gap beside the lowest class`, async ({
    page,
  }, info) => {
    await page.setViewportSize(SIZES.desktop);
    await openScene(page, dist, `theme=${theme}&guide`);
    const scene = await page.evaluate(() => globalThis.buildingsScene.colours);
    const { colours } = await capture(
      page,
      ZONE_VIEW,
      0.5,
      {
        low: ZONES[0]!.sample,
        gap: ZONES[1]!.sample,
        // The outer edge of the unfilled district. Allow for subpixel placement.
        edge: [...at(-40, 332), 0],
      },
      false,
      2,
    );
    await info.attach('guide-' + theme, {
      body: await page.screenshot(),
      contentType: 'image/png',
    });
    expect(colours.low).toBe(scene.ramp[0]);
    expect(colours.gap).toBe(scene.edge);
    expect(colours.low).not.toBe(colours.gap);
    expect(
      Object.entries(colours).some(
        ([name, colour]) => name.startsWith('edge') && colour !== scene.edge,
      ),
    ).toBe(true);
    report('guide', { theme, low: colours.low, gap: colours.gap });
  });

  test(`${theme}: each zone class keeps the colour of its key under the buildings and their shadows`, async ({
    page,
  }) => {
    await page.setViewportSize(SIZES.desktop);
    await openScene(page, dist, `theme=${theme}`);
    const scene = await page.evaluate(() => globalThis.buildingsScene.colours);
    // The ramp of each theme (DES-19) runs from dark to light in the dark
    // theme and from light to dark in the light one; the roofs are read over
    // its two darkest classes.
    const light = (zone: (typeof ZONES)[number]) =>
      luminance(scene.ramp[ZONES.indexOf(zone)]!);
    expect(new Set(scene.ramp).size, 'five_key_colours').toBe(ZONES.length);
    expect(light(ZONES[0]!) < light(ZONES.at(-1)!), 'ramp_of_the_theme').toBe(
      theme === 'dark',
    );
    const darkest = [...ZONES].sort((a, b) => light(a) - light(b)).slice(0, 2);
    const points: Points = Object.fromEntries([
      ...ZONES.map((zone) => [zone.classId, zone.sample]),
      ...darkest.map((zone) => [`roof_${zone.classId}`, roofOf(zone.low)]),
    ]);
    for (const [hour, fraction] of HOURS) {
      const drawn = await capture(page, ZONE_VIEW, fraction, points);
      expect(drawn.raised, `${hour}_towers_raised`).toEqual(
        expect.arrayContaining(ZONES.map((zone) => zone.tower.key)),
      );
      const bare = await capture(page, ZONE_VIEW, fraction, points, false);
      expect(bare.raised, `${hour}_no_building`).toEqual([]);
      ZONES.forEach((zone, index) => {
        expect
          .soft(drawn.colours[zone.classId], `${hour}_${zone.classId}_shaded`)
          .toBe(bare.colours[zone.classId]);
        expect
          .soft(bare.colours[zone.classId], `${hour}_${zone.classId}_key`)
          .toBe(scene.ramp[index]);
      });
      report('zones', {
        theme,
        hour,
        under: ZONES.map((zone) => drawn.colours[zone.classId]),
        bare: ZONES.map((zone) => bare.colours[zone.classId]),
        // The roof of a low block read over the two darkest zone colours.
        roofOverDarkest: darkest.map((zone) => ({
          roof: drawn.colours[`roof_${zone.classId}`],
          zone: bare.colours[zone.classId],
          contrast: two(
            contrastRatio(
              drawn.colours[`roof_${zone.classId}`]!,
              bare.colours[zone.classId]!,
            ),
          ),
        })),
      });
    }
  });

  test(`${theme}: zoom 13, 14, 13, 14 in one page shows the buildings each time`, async ({
    page,
  }) => {
    await page.setViewportSize(SIZES.desktop);
    await openScene(page, dist, `theme=${theme}`);
    for (const [step, zoom] of [13, 14, 13, 14].entries()) {
      const shown = await capture(page, above(HOUSE, zoom), 0.5, {
        block: roofOf(HOUSE),
        land: [...at(-70, 200), 0],
      });
      const seen = contrastRatio(shown.colours.block!, shown.colours.land!);
      report('zoom', { theme, step, zoom, ...shown.colours, seen: two(seen) });
      if (zoom < 14) {
        expect
          .soft(shown.raised, `step_${step}_zoom_${zoom}_no_raised_building`)
          .toEqual([]);
        expect
          .soft(seen, `step_${step}_zoom_${zoom}_flat_footprint_seen`)
          .toBeGreaterThanOrEqual(1.5);
      } else {
        expect
          .soft(shown.raised, `step_${step}_zoom_${zoom}_raised`)
          .toContain(HOUSE.key);
        expect
          .soft(seen, `step_${step}_zoom_${zoom}_raised_roof_seen`)
          .toBeGreaterThanOrEqual(3);
      }
    }
  });

  test(`${theme}: close to the ground and tilted, the mark of an address is seen on the roof over it, with its edge`, async ({
    page,
  }) => {
    await page.setViewportSize(SIZES.desktop);
    await openScene(page, dist, `theme=${theme}`);
    const scene = await page.evaluate(() => globalThis.buildingsScene.colours);
    const points: Points = { mark: ADDRESS };
    const roofed = await capture(
      page,
      NEAR_ADDRESS,
      0.5,
      points,
      true,
      MARK_REACH,
    );
    expect(roofed.raised, 'building_over_the_address').toContain(COVERED.key);
    const bare = await capture(
      page,
      NEAR_ADDRESS,
      0.5,
      points,
      false,
      MARK_REACH,
    );
    expect(bare.raised, 'no_building').toEqual([]);
    // The middle of the mark has the colour of the mark, under a roof or not.
    expect.soft(roofed.colours.mark, 'mark_seen_on_the_roof').toBe(scene.mark);
    expect
      .soft(bare.colours.mark, 'mark_seen_without_the_building')
      .toBe(scene.mark);
    // How far a colour stands from the colour of the ground, the edge's own.
    const apart = (colour: string) => contrastRatio(colour, scene.edge);
    for (const [side, sign] of [
      ['left', -1],
      ['right', 1],
    ] as const) {
      const roof = roofed.colours[`mark@${sign * MARK_REACH},0`]!;
      // The two rows beside the middle line of the mark: of the pixels
      // between its middle and the roof, the one nearest the ground colour.
      const edge = EDGE_STEPS.flatMap((step) =>
        [-1, 0].map((row) => roofed.colours[`mark@${sign * step},${row}`]!),
      ).sort((a, b) => apart(a) - apart(b))[0]!;
      report('mark', {
        theme,
        side,
        mark: roofed.colours.mark,
        bare: bare.colours.mark,
        edge,
        roof,
        markToken: scene.mark,
        edgeToken: scene.edge,
        edgeToGround: two(apart(edge)),
        markToGround: two(apart(scene.mark)),
        roofToGround: two(apart(roof)),
        edgeToRoof: two(contrastRatio(edge, roof)),
      });
      expect
        .soft(apart(roof), `${side}_roof_beside_the_mark`)
        .toBeGreaterThanOrEqual(3);
      expect
        .soft(apart(edge), `${side}_edge_nearer_the_ground_than_the_mark`)
        .toBeLessThan(apart(scene.mark));
      expect
        .soft(contrastRatio(edge, roof), `${side}_edge_told_from_the_roof`)
        .toBeGreaterThanOrEqual(1.5);
    }
  });
}

test('a move at zoom 15 raises the buildings that come into view, and only the ones in view', async ({
  page,
}) => {
  await page.setViewportSize(SIZES.desktop);
  await openScene(page, dist, 'theme=dark');
  const first = await capture(page, above(HOUSE, 15), 0.5, {
    roof: roofOf(HOUSE),
  });
  expect.soft(first.raised, 'first_view_raised').toContain(HOUSE.key);
  expect.soft(first.raised, 'far_block_out_of_view').not.toContain(FAR.key);
  const moved = await capture(page, above(FAR, 15), 0.5, {
    roof: roofOf(FAR),
    land: [...at(FAR.east + 30, 200), 0],
  });
  expect.soft(moved.raised, 'moved_view_raised').toContain(FAR.key);
  expect.soft(moved.raised, 'first_block_left_behind').not.toContain(HOUSE.key);
  expect
    .soft(
      contrastRatio(moved.colours.roof!, moved.colours.land!),
      'moved_roof_against_land',
    )
    .toBeGreaterThanOrEqual(3);
});
