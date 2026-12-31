// @vitest-environment jsdom
/**
 * A second spot beside an accepted place (S3-T31, S3-T32): it asks nothing
 * until the visitor compares, and the two places stand side by side with the
 * same rows. The map, the service and every answer are invented.
 */
import { act, cleanup, fireEvent } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { text, type Language, type StringKey } from '../../src/i18n';
import { startOver } from '../../src/journeys/answer/turns';
import { releaseAreaClient, resetArea } from '../../src/state/area-actions';
import { getArea } from '../../src/state/store';
import { FRAME, map } from '../fixtures/pressed-map';
import {
  card,
  mountPage,
  press,
  pressGround,
  slotOf,
} from '../fixtures/pressed-page';
import {
  addRange,
  areaIdOf,
  placeService,
  SECOND_SPOT,
  SPOT,
  spotAnswer,
} from '../fixtures/pressed-place';

vi.mock(
  '../../src/api/public-layer',
  async () => (await import('../fixtures/pressed-map')).publicLayer,
);
vi.mock(
  '../../src/stage/layers/overlay',
  async () => (await import('../fixtures/pressed-map')).overlay,
);
vi.mock(
  '../../src/stage/map-boot',
  async () => (await import('../fixtures/pressed-map')).mapBoot,
);

const MAKE = '/api/tools/make_area';
const POINT = '/api/tools/point_context';
const MIDDLE = FRAME / 2;
/** The pixel of SECOND_SPOT on the invented map. */
const OTHER = {
  x: SECOND_SPOT.longitude * FRAME,
  y: SECOND_SPOT.latitude * FRAME,
};
const FIRST = { mode: 'distance', cutoff: 500 } as const;
const WALK = { mode: 'walk', cutoff: 10 } as const;
const LANGUAGES: readonly Language[] = ['en', 'ar'];
/** Words that would rank one place over the other. */
const RANKING =
  /\b(better|worse|best|worst|more|less|higher|lower)\b|أفضل|أسوأ|أكثر|أقل|أعلى|أدنى/iu;

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  cleanup();
  act(() => {
    startOver();
    resetArea();
  });
  map.forget();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  history.replaceState(null, '', '/');
});

/** How the identifier of the first spot ends, at every reach. */
const FIRST_TAIL = `/${SPOT.latitude.toFixed(6)}/${SPOT.longitude.toFixed(6)}`;

/** The second spot is listed by one directory only: it lacks a row. */
function twoPlaces() {
  return placeService({
    answer: (areaId, first) =>
      spotAnswer(areaId, {
        first,
        directories: areaId.endsWith(FIRST_TAIL) ? 2 : 1,
      }),
  });
}

const second = (root: ParentNode) =>
  card(root)?.querySelector<HTMLElement>('[data-part="second-place"]');
const compared = (root: ParentNode) =>
  card(root)?.querySelector<HTMLElement>('[data-part="place-compare"]');
const act1 = (root: ParentNode, name: string) =>
  press(card(root)?.querySelector(`[data-action="second-${name}"]`));

describe.each(LANGUAGES)('the %s page', (language) => {
  const t = (key: StringKey) => text(language, key);

  it.each([
    ['missing client', 'failed'],
    ['broken', 'failed'],
    ['sea', 'outside'],
    ['empty', 'no_data'],
    ['refused evidence', 'failed'],
  ] as const)(
    'T6 keeps the second card when the first has %s',
    async (cause, phase) => {
      const { root, service } = await mountPage({ language });
      await pressGround(MIDDLE, MIDDLE);
      await pressGround(OTHER.x, OTHER.y);
      const kept = structuredClone(getArea().second);
      expect(kept?.phase).toBe('offered');
      if (cause === 'missing client') releaseAreaClient();
      else if (cause === 'refused evidence') {
        service.state.answer = (id, first) => {
          const answer = spotAnswer(id, { first });
          return { ...answer, body: { ...answer.body, status: 'INVALID' } };
        };
      } else service.state[cause] = [SPOT];
      await press(card(root)?.querySelector('[data-reach="walk-b"]'));
      expect(getArea().choice?.phase).toBe(phase);
      expect(getArea().second).toStrictEqual(kept);
      expect(second(root)?.querySelector('[role=status]')?.textContent).toBe(
        t('pick.second.offer'),
      );
    },
  );

  it('T6 resumes comparison after retrying the first place', async () => {
    const { root, service } = await mountPage({ language });
    await pressGround(MIDDLE, MIDDLE);
    await pressGround(OTHER.x, OTHER.y);
    await act1(root, 'compare');
    expect(compared(root)).not.toBeNull();
    service.state.broken = [SPOT];
    await press(card(root)?.querySelector('[data-reach="walk-b"]'));
    expect(getArea().choice?.phase).toBe('failed');
    expect(getArea().second?.phase).toBe('pending');
    expect(getArea().second?.answer).toBeNull();
    service.state.broken = [];
    await press(card(root)?.querySelector('[data-action=place-retry]'));
    expect(getArea().second?.centre).toStrictEqual(SECOND_SPOT);
    expect(compared(root)).not.toBeNull();
  });

  it('T6 an outside second place loses only its pin', async () => {
    const service = placeService({ sea: [SECOND_SPOT] });
    const { root } = await mountPage({ language, service });
    await pressGround(MIDDLE, MIDDLE);
    const first = getArea().choice!;
    const before = structuredClone(first.answer!.read);
    await pressGround(OTHER.x, OTHER.y);
    expect(root.querySelector('[data-part=second-pin]')).not.toBeNull();
    await act1(root, 'compare');
    expect(second(root)?.dataset.phase).toBe('outside');
    expect(second(root)?.querySelector('[role=status]')?.textContent).toBe(
      t('pick.outside'),
    );
    expect(getArea().choice).toBe(first);
    expect(getArea().choice?.answer?.read).toStrictEqual(before);
    expect(slotOf(root, 'district')).not.toBeNull();
    expect(root.querySelector('[data-part=pin]')).not.toBeNull();
    expect(root.querySelector('[data-part=second-pin]')).toBeNull();
  });

  it('T9 a press beside an accepted place asks nothing, marks the spot and offers three buttons', async () => {
    const { root, service } = await mountPage({ language });
    await pressGround(MIDDLE, MIDDLE);
    expect(card(root)?.dataset.phase).toBe('accepted');
    const held = getArea().choice?.answer;
    const before = service.posted.length;
    expect(second(root)).toBeNull();
    await pressGround(OTHER.x, OTHER.y);
    expect(service.posted).toHaveLength(before);
    expect(root.querySelectorAll('[data-part="second-pin"]')).toHaveLength(1);
    expect(root.querySelectorAll('[data-part="pin"]')).toHaveLength(1);
    expect(second(root)?.querySelector('[role="status"]')?.textContent).toBe(
      t('pick.second.offer'),
    );
    expect(
      [...second(root)!.querySelectorAll('button')].map(
        (button) => button.textContent,
      ),
    ).toStrictEqual([
      t('pick.second.compare'),
      t('pick.second.change'),
      t('pick.second.cancel'),
    ]);
    // The first place and its answer stand as they were.
    expect(getArea().choice?.answer).toBe(held);
    expect(getArea().choice?.centre).toStrictEqual(SPOT);
    expect(slotOf(root, 'district')).not.toBeNull();
    expect(compared(root)).toBeNull();
  });

  it.each(['first', 'second'] as const)(
    'T3 the %s place has a range beside the same use and a genuinely missing use',
    async (side) => {
      const service = placeService({
        answer: (areaId, first) => {
          const answer = spotAnswer(areaId, { first });
          if (areaId.endsWith(FIRST_TAIL) === (side === 'first')) {
            addRange(answer, 'commercial');
            addRange(answer, 'ResidentialPrices', 'per_m2');
          }
          return answer;
        },
      });
      const { root } = await mountPage({ language, service });
      await pressGround(MIDDLE, MIDDLE);
      expect(card(root)?.dataset.phase).toBe('accepted');
      await pressGround(OTHER.x, OTHER.y);
      await act1(root, 'compare');
      const table = compared(root);
      expect(table).not.toBeNull();
      const opposite = side === 'first' ? 'second' : 'first';
      const row = table?.querySelector(
        '[data-row="district.0.price.commercial.per_ft2"]',
      );
      expect(
        row?.querySelectorAll(`[data-side="${side}"] .guide-limit`)?.length,
      ).toBe(2);
      expect(
        row?.querySelectorAll(
          `[data-side="${opposite}"] [data-fact-chip="value"]`,
        )?.length,
      ).toBe(2);
      expect(row?.textContent).not.toContain(t('pick.compare.absent'));
      expect(
        table?.querySelector(
          `[data-row="district.0.price.ResidentialPrices.per_m2"] [data-side="${opposite}"]`,
        )?.textContent,
      ).toBe(t('pick.compare.absent'));
    },
  );

  it('T9 compare asks the second at the reach of the first and shows the same rows side by side', async () => {
    const service = twoPlaces();
    const { root } = await mountPage({ language, service });
    await pressGround(MIDDLE, MIDDLE);
    expect(card(root)?.dataset.phase).toBe('accepted');
    await press(card(root)?.querySelector('[data-reach="walk-b"]'));
    const single = [
      ...card(root)!.querySelectorAll<HTMLElement>('[data-slot]'),
    ].map((part) => part.dataset.slot);
    await pressGround(OTHER.x, OTHER.y);
    const before = service.posted.length;
    await act1(root, 'compare');
    expect(service.posted.slice(before)).toStrictEqual([
      { path: MAKE, body: { ...SECOND_SPOT, ...WALK } },
      { path: POINT, body: { area_id: areaIdOf(SECOND_SPOT, WALK) } },
    ]);
    const view = compared(root)!;
    expect(view).not.toBeNull();
    expect(view.querySelector('h2')?.textContent).toBe(t('pick.compare.title'));
    // The same parts in the same order as the card of one place.
    expect(
      [...view.querySelectorAll<HTMLElement>('[data-slot]')].map(
        (part) => part.dataset.slot,
      ),
    ).toStrictEqual(single);
    const rows = [
      ...view.querySelectorAll<HTMLElement>('.compare-rows [data-row]'),
    ];
    expect(rows.length).toBeGreaterThan(20);
    for (const row of rows) {
      expect(row.querySelectorAll('[data-side="first"]')).toHaveLength(1);
      expect(row.querySelectorAll('[data-side="second"]')).toHaveLength(1);
    }
    // Each value with its own year and its own source, on its own side.
    const price = view.querySelector('[data-row^="district.0.price."]')!;
    for (const side of ['first', 'second']) {
      const cell = price.querySelector(`[data-side="${side}"]`)!;
      expect(cell.querySelectorAll('[data-fact-chip="value"]').length).toBe(2);
      expect(cell.querySelector('[data-kind="calendar_year"]')).not.toBeNull();
      expect(
        view.querySelector(
          `[data-row="district.source"] [data-side="${side}"] [data-source]`,
        ),
      ).not.toBeNull();
    }
    // A row that one place lacks says so on that side, and only there.
    const lacking = view.querySelector(
      '[data-row="places.count.pub_place_fsq"]',
    )!;
    expect(
      lacking.querySelector('[data-side="first"] [data-fact-chip="value"]'),
    ).not.toBeNull();
    expect(lacking.querySelector('[data-side="second"]')?.textContent).toBe(
      t('pick.compare.absent'),
    );
    // No figure of the page's own: every chip stands in one of the two sides.
    expect(view.querySelectorAll('[data-fact-chip="value"]')).toHaveLength(
      view.querySelectorAll('[data-side] [data-fact-chip="value"]').length,
    );
    expect(view.textContent).not.toMatch(RANKING);
    expect(view.querySelector('[data-direction], [data-rank]')).toBeNull();
    // The card of one place does not stand beside the comparison.
    expect(card(root)!.querySelectorAll('[data-slot="district"]')).toHaveLength(
      1,
    );
    expect(root.querySelectorAll('[data-part="second-pin"]')).toHaveLength(1);
  });

  it('T9 another reach asks both places again at that reach, and never mixes two reaches', async () => {
    const service = twoPlaces();
    const { root } = await mountPage({ language, service });
    await pressGround(MIDDLE, MIDDLE);
    expect(card(root)?.dataset.phase).toBe('accepted');
    await pressGround(OTHER.x, OTHER.y);
    await act1(root, 'compare');
    const before = service.posted.length;
    await press(card(root)?.querySelector('[data-reach="walk-b"]'));
    expect(service.posted.slice(before)).toStrictEqual([
      { path: MAKE, body: { ...SPOT, ...WALK } },
      { path: POINT, body: { area_id: areaIdOf(SPOT, WALK) } },
      { path: MAKE, body: { ...SECOND_SPOT, ...WALK } },
      { path: POINT, body: { area_id: areaIdOf(SECOND_SPOT, WALK) } },
    ]);
    expect(compared(root)).not.toBeNull();
    expect(
      card(root)?.querySelectorAll('[data-reach][aria-pressed="true"]'),
    ).toHaveLength(1);
    expect(
      card(root)
        ?.querySelector('[data-reach][aria-pressed="true"]')
        ?.getAttribute('data-reach'),
    ).toBe('walk-b');
  });

  it('T9 cancel leaves the first place and its answer as they were', async () => {
    const { root, service } = await mountPage({ language });
    await pressGround(MIDDLE, MIDDLE);
    expect(card(root)?.dataset.phase).toBe('accepted');
    const held = getArea().choice?.answer;
    for (const compare of [false, true]) {
      await pressGround(OTHER.x, OTHER.y);
      if (compare) await act1(root, 'compare');
      const before = service.posted.length;
      await act1(root, 'cancel');
      expect(second(root)).toBeNull();
      expect(compared(root)).toBeNull();
      expect(root.querySelector('[data-part="second-pin"]')).toBeNull();
      expect(getArea().second).toBeNull();
      expect(getArea().choice?.answer).toBe(held);
      expect(getArea().choice?.centre).toStrictEqual(SPOT);
      expect(root.querySelectorAll('[data-part="pin"]')).toHaveLength(1);
      expect(slotOf(root, 'district')).not.toBeNull();
      expect(service.posted).toHaveLength(before);
    }
  });

  it('T9 change makes the second spot the place, and Back brings the first as it was', async () => {
    const { root, service } = await mountPage({ language });
    await pressGround(MIDDLE, MIDDLE);
    expect(card(root)?.dataset.phase).toBe('accepted');
    const held = getArea().choice?.answer;
    await pressGround(OTHER.x, OTHER.y);
    const before = service.posted.length;
    await act1(root, 'change');
    expect(service.posted.slice(before)).toStrictEqual([
      { path: MAKE, body: { ...SECOND_SPOT, ...FIRST } },
      { path: POINT, body: { area_id: areaIdOf(SECOND_SPOT, FIRST) } },
    ]);
    expect(getArea().choice?.centre).toStrictEqual(SECOND_SPOT);
    expect(second(root)).toBeNull();
    expect(root.querySelector('[data-part="second-pin"]')).toBeNull();
    const asked = service.posted.length;
    await press(card(root)?.querySelector('[data-action="place-back"]'));
    expect(getArea().choice?.answer).toBe(held);
    expect(getArea().choice?.centre).toStrictEqual(SPOT);
    expect(slotOf(root, 'district')).not.toBeNull();
    expect(service.posted).toHaveLength(asked);
    await press(card(root)?.querySelector('[data-action="place-back"]'));
    expect(card(root)).toBeNull();
  });

  it('T10 Back and Escape lead from the comparison to the first place alone', async () => {
    const { root, service } = await mountPage({ language });
    await pressGround(MIDDLE, MIDDLE);
    expect(card(root)?.dataset.phase).toBe('accepted');
    const held = getArea().choice?.answer;
    for (const leave of [
      () => press(card(root)?.querySelector('[data-action="place-back"]')),
      async () => {
        await act(async () => {
          fireEvent.keyDown(card(root)!, { key: 'Escape' });
        });
      },
    ]) {
      await pressGround(OTHER.x, OTHER.y);
      await act1(root, 'compare');
      expect(compared(root)).not.toBeNull();
      const before = service.posted.length;
      await leave();
      expect(compared(root)).toBeNull();
      expect(second(root)).toBeNull();
      expect(card(root)?.dataset.phase).toBe('accepted');
      expect(getArea().choice?.answer).toBe(held);
      expect(slotOf(root, 'district')).not.toBeNull();
      expect(service.posted).toHaveLength(before);
    }
  });

  it('T10 Start over clears both places and both answers', async () => {
    const { root } = await mountPage({ language });
    await pressGround(MIDDLE, MIDDLE);
    expect(card(root)?.dataset.phase).toBe('accepted');
    await pressGround(OTHER.x, OTHER.y);
    await act1(root, 'compare');
    expect(getArea().second?.answer).not.toBeNull();
    await press(root.querySelector('[data-control="reset"]'));
    expect(card(root)).toBeNull();
    expect(getArea().choice).toBeUndefined();
    expect(getArea().second).toBeUndefined();
    expect(root.querySelector('[data-part="pin"]')).toBeNull();
    expect(root.querySelector('[data-part="second-pin"]')).toBeNull();
  });
});
