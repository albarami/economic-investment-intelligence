// @vitest-environment jsdom
/**
 * The card of a pressed place on the mounted opening (S3-T31, S3-T32). The
 * map, the two searchable lists, the service and every answer are invented.
 */
import { act, cleanup, fireEvent, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { text, type Language, type StringKey } from '../../src/i18n';
import { startOver } from '../../src/journeys/answer/turns';
import { question } from '../../src/journeys/opening/routes';
import { resetArea } from '../../src/state/area-actions';
import { getArea } from '../../src/state/store';
import { FRAME, map } from '../fixtures/pressed-map';
import {
  card,
  flush,
  MARK_NAME,
  MARK_NAME_AR,
  mountPage,
  press,
  pressGround,
  slotOf,
} from '../fixtures/pressed-page';
import {
  areaIdOf,
  emptyPart,
  hereOf,
  MARK_SPOT,
  placeService,
  SPOT,
  spotAnswer,
  type SpotAnswer,
} from '../fixtures/pressed-place';
import { forgetSeen, INVENTED_TABLE, seen } from '../support/answer-shell';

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
/** The pixel of SPOT on the invented map. */
const MIDDLE = FRAME / 2;
const FIRST = { mode: 'distance', cutoff: 500 } as const;
const SPOT_ID = areaIdOf(SPOT, FIRST);
const LANGUAGES: readonly Language[] = ['en', 'ar'];
/** No coordinate, and no identifier that holds one. */
const POINT_TEXT = /ma1\/|latitude|longitude|0\.5000|0\.6100|0\.4200/u;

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
  forgetSeen();
  vi.restoreAllMocks();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  history.replaceState(null, '', '/');
});

/** A service that keeps each answer it gave, changed by the test first. */
function serviceWith(
  change: (answer: SpotAnswer) => void = () => undefined,
  options: Parameters<typeof placeService>[0] = {},
) {
  const answers: SpotAnswer[] = [];
  const service = placeService({
    ...options,
    answer(areaId, first) {
      const answer = spotAnswer(areaId, { first });
      change(answer);
      answers.push(answer);
      return answer;
    },
  });
  return { service, answers };
}

function status(root: ParentNode): string | null | undefined {
  return card(root)?.querySelector('[data-part="place-status"]')?.textContent;
}

function slotKeys(root: ParentNode): string[] {
  return [
    ...(card(root)?.querySelectorAll<HTMLElement>('[data-slot]') ?? []),
  ].map((part) => part.dataset.slot as string);
}

describe.each(LANGUAGES)('the %s page', (language) => {
  const t = (key: StringKey) => text(language, key);

  it('keeps review marks and bare keys off the opening, a place card and its answer', async () => {
    const { root } = await mountPage({ language });
    const clean = () => {
      const words = root.textContent;
      expect(words).not.toMatch(
        /pending-native-review|model-review|native-reviewed/u,
      );
      expect(words).not.toMatch(
        /(?:atlas|opening|pick|answer|market|places|layers)\.[a-zA-Z_]+/u,
      );
    };
    expect(root.querySelector('.public-opening h1')).not.toBeNull();
    clean();
    await pressGround(MIDDLE, MIDDLE);
    expect(card(root)?.dataset.phase).toBe('accepted');
    clean();
    await press(
      card(root)?.querySelector('[data-question="electricity_growth"]'),
    );
    expect(root.querySelector('[data-part=answer-page]')).not.toBeNull();
    clean();
  });

  it('T1 a press on land asks for that point and shows one pin, its reach and the card', async () => {
    const { root, service } = await mountPage({ language });
    expect(card(root)).toBeNull();
    await pressGround(MIDDLE, MIDDLE);
    expect(service.posted).toStrictEqual([
      { path: MAKE, body: { ...SPOT, ...FIRST } },
      { path: POINT, body: { area_id: SPOT_ID } },
    ]);
    expect(card(root)?.dataset.phase).toBe('accepted');
    expect(root.querySelectorAll('[data-part="pin"]')).toHaveLength(1);
    expect(getArea().choice?.centre).toStrictEqual(SPOT);
    expect(root.querySelectorAll('[data-part="outline"]')).toHaveLength(1);
    const heading = card(root)?.querySelector('h1');
    expect(heading?.textContent).toContain(t('pick.kicker'));
    expect(heading?.textContent).toContain(
      language === 'en' ? 'INVENTED-District one' : 'منطقة مخترعة one',
    );
    expect(heading?.textContent).toContain(
      language === 'en' ? 'INVENTED-Municipality' : 'بلدية مخترعة',
    );
    expect(
      card(root)?.querySelector('details.place-reach')?.hasAttribute('open'),
    ).toBe(false);
    expect(
      card(root)?.querySelectorAll('details.place-reach [data-reach]'),
    ).toHaveLength(9);
    expect(status(root)).toBe('');
    expect(slotOf(root, 'district')).not.toBeNull();
  });

  it('T1 a place still on its way says that it is read, with no pin and no answer', async () => {
    const { root } = await mountPage({
      language,
      service: placeService({ manual: true }),
    });
    await pressGround(MIDDLE, MIDDLE);
    expect(card(root)?.dataset.phase).toBe('pending');
    expect(status(root)).toBe(t('pick.reading'));
    expect(root.querySelector('[data-part="pin"]')).toBeNull();
    expect(slotKeys(root)).toStrictEqual([]);
  });

  it.each([
    ['the sea or abroad', 'sea', 'pick.outside'],
    ['a place without data', 'empty', 'pick.noData'],
  ] as const)(
    'T1 %s has its sentence, and no pin, no reach and no answer',
    async (_name, option, words) => {
      const { root, service } = await mountPage({
        language,
        service: placeService({ [option]: [SPOT] }),
      });
      await pressGround(MIDDLE, MIDDLE);
      expect(service.posted).toStrictEqual([
        { path: MAKE, body: { ...SPOT, ...FIRST } },
      ]);
      expect(status(root)).toBe(t(words));
      expect(root.querySelector('[data-part="pin"]')).toBeNull();
      expect(root.querySelector('[data-part="outline"]')).toBeNull();
      expect(card(root)?.querySelector('[data-reach]')).toBeNull();
      expect(slotKeys(root)).toStrictEqual([]);
      expect(
        card(root)?.querySelector('[data-action="place-retry"]'),
      ).toBeNull();
    },
  );

  it('T1 a failed request has its sentence and Retry, which asks the same again', async () => {
    const service = placeService({ broken: [SPOT] });
    const { root } = await mountPage({ language, service });
    await pressGround(MIDDLE, MIDDLE);
    expect(card(root)?.querySelector('[role="alert"]')?.textContent).toBe(
      t('pick.failed'),
    );
    expect(root.querySelector('[data-part="pin"]')).toBeNull();
    expect(slotKeys(root)).toStrictEqual([]);
    const retry = card(root)?.querySelector('[data-action="place-retry"]');
    expect(retry?.textContent).toBe(t('pick.retry'));
    service.state.broken = [];
    await press(retry);
    expect(service.posted).toStrictEqual([
      { path: MAKE, body: { ...SPOT, ...FIRST } },
      { path: MAKE, body: { ...SPOT, ...FIRST } },
      { path: POINT, body: { area_id: SPOT_ID } },
    ]);
    expect(card(root)?.dataset.phase).toBe('accepted');
    expect(card(root)?.querySelector('[role="alert"]')).toBeNull();
  });

  it('T2 one press chooses; a drag, a pinch, a wheel zoom, a double press and a control choose nothing', async () => {
    const { root, service } = await mountPage({ language });
    const moved = async (type: string) => {
      await act(async () => {
        map.emit('click', { x: MIDDLE, y: MIDDLE });
        map.emit(type);
        await vi.advanceTimersByTimeAsync(2000);
      });
    };
    for (const type of ['dragstart', 'zoomstart', 'movestart', 'dblclick'])
      await moved(type);
    await moved('click');
    await press(root.querySelector('.opening-camera button'));
    await press(screen.getByRole('searchbox'));
    expect(service.posted).toStrictEqual([]);
    expect(card(root)).toBeNull();
    await pressGround(MIDDLE, MIDDLE);
    expect(service.posted.map((sent) => sent.path)).toStrictEqual([
      MAKE,
      POINT,
    ]);
  });

  it('T3 a mark opens its detail with one button, which chooses its published position and name', async () => {
    const { root, service } = await mountPage({ language });
    const field = screen.getByRole('searchbox');
    fireEvent.change(field, { target: { value: 'Zuhra' } });
    await act(async () => {
      fireEvent.submit(field.closest('form')!);
    });
    await flush();
    await press(root.querySelector('[data-local-hit]'));
    const detail = root.querySelector('.opening-feature');
    expect(detail).not.toBeNull();
    expect(root.querySelector('[data-mark]')).not.toBeNull();
    expect(
      detail?.querySelector('[data-action="source-chain"]'),
    ).not.toBeNull();
    const use = detail?.querySelectorAll('[data-action="use-place"]');
    expect(use).toHaveLength(1);
    expect(use?.[0]?.textContent).toBe(t('pick.use'));
    expect(service.posted).toStrictEqual([]);
    await press(use?.[0]);
    expect(service.posted).toStrictEqual([
      { path: MAKE, body: { ...MARK_SPOT, ...FIRST } },
      { path: POINT, body: { area_id: areaIdOf(MARK_SPOT, FIRST) } },
    ]);
    expect(root.querySelector('.opening-feature')).toBeNull();
    expect(card(root)?.querySelector('h1 bdi')?.textContent).toBe(
      language === 'ar' ? MARK_NAME_AR : MARK_NAME,
    );
    expect(getArea().choice?.centre).toStrictEqual(MARK_SPOT);
  });

  it('T4 the named target moves with the arrow keys, never mirrored, and Enter chooses its point', async () => {
    const { root, service } = await mountPage({ language });
    const target = root.querySelector<HTMLElement>(
      '[data-part="place-target"]',
    );
    expect(target?.getAttribute('aria-label')).toBe(t('pick.target'));
    const focused: Element[] = [];
    document.addEventListener('focusin', (event) => {
      if (event.target instanceof Element) focused.push(event.target);
    });
    await act(async () => {
      target?.focus();
      // Left is left on the screen in both languages: the map is not mirrored.
      fireEvent.keyDown(target!, { key: 'ArrowLeft' });
      fireEvent.keyDown(target!, { key: 'ArrowLeft' });
      fireEvent.keyDown(target!, { key: 'ArrowDown' });
    });
    await act(async () => {
      fireEvent.keyDown(root.querySelector('[data-part="place-target"]')!, {
        key: 'Enter',
      });
    });
    await flush();
    const point = {
      longitude: (MIDDLE - 32) / FRAME,
      latitude: (MIDDLE + 16) / FRAME,
    };
    expect(service.posted[0]).toStrictEqual({
      path: MAKE,
      body: { ...point, ...FIRST },
    });
    // The heading of the card takes the focus, and is said once.
    const heading = card(root)?.querySelector('h1');
    expect(heading).not.toBeNull();
    expect(document.activeElement).toBe(heading);
    expect(focused.filter((node) => node === heading)).toHaveLength(1);
    expect(card(root)?.querySelectorAll('[role="status"]')).toHaveLength(1);
    expect(status(root)).toBe('');
    expect(card(root)?.querySelector('[role="alert"]')).toBeNull();
  });

  it.each([
    [
      'permitted_use',
      JSON.stringify({ LU_ENG: 'INVENTED permitted', LU_ARB: 'وصف مخترع' }),
      language === 'ar' ? 'وصف مخترع' : 'INVENTED permitted',
    ],
    ['height_rule', '{}', null],
    ['height_rule', '[ ]', null],
    [
      'setback_rule',
      JSON.stringify({ FIELD: 'INVENTED setback' }),
      'INVENTED setback',
    ],
  ] as const)(
    'shows the published zoning words without keys for %s',
    async (field, raw, expected) => {
      const { service } = serviceWith((answer) => {
        const item = (
          hereOf(answer).zoning!.items as { words: Record<string, string> }[]
        )[0]!;
        item.words[field] = raw;
      });
      const { root } = await mountPage({ language, service });
      await pressGround(MIDDLE, MIDDLE);
      const zone = slotOf(root, 'zoning')!;
      expect(zone.textContent).not.toContain(raw);
      if (expected) expect(zone.textContent).toContain(expected);
      else
        expect(
          zone.querySelector('[data-row="zoning.0.heightRule"]'),
        ).toBeNull();
      expect(
        zone.querySelector(
          '[data-row="zoning.0.record"] [data-fact-chip=value]',
        ),
      ).not.toBeNull();
    },
  );

  it('T5 the card shows every part in the order of the service, each with its words, date and source', async () => {
    const { service, answers } = serviceWith((answer) => {
      // Another order than the page would choose for itself.
      const here = hereOf(answer) as unknown as { order: string[] };
      here.order = [...here.order].reverse();
    });
    const { root } = await mountPage({ language, service });
    await pressGround(MIDDLE, MIDDLE);
    expect(answers).toHaveLength(1);
    const sent = (
      hereOf(answers[0]!) as unknown as { order: string[] }
    ).order.filter((key) => key !== 'multiple');
    expect(sent[0]).toBe('municipality');
    expect(slotKeys(root)).toStrictEqual(sent);
    for (const key of sent) {
      const part = slotOf(root, key)!;
      expect(part.querySelector('h2')?.textContent).toBe(
        t(`pick.${key}.title` as StringKey),
      );
      // Each part names its source, with the date on which it was retrieved.
      expect(part.querySelector('[data-source]')?.textContent).toContain(
        t('pick.source'),
      );
      expect(
        part.querySelector('[data-source] [data-kind="calendar_date"]'),
      ).not.toBeNull();
    }
    // The geography of a figure stands beside it in words.
    const price = slotOf(root, 'district')?.querySelector(
      '[data-row^="district.0.price."]',
    );
    expect(price?.textContent).toContain(t('pick.district.where'));
    expect(price?.querySelector('[data-kind="calendar_year"]')).not.toBeNull();
    expect(
      slotOf(root, 'municipality')?.querySelector(
        '[data-row="municipality.0.licences.held"]',
      )?.textContent,
    ).toContain(t('pick.municipality.where'));
    // A listing is a listing, a plan is no permit, a planned station is planned.
    expect(slotOf(root, 'building')?.textContent).toContain(
      t('pick.building.listed'),
    );
    expect(slotOf(root, 'zoning')?.textContent).toContain(
      t('pick.zoning.note'),
    );
    expect(slotOf(root, 'station')?.textContent).toContain(
      t('pick.station.planned'),
    );
    for (const key of ['nearest', 'station'])
      expect(
        slotOf(root, key)?.querySelector(`[data-row="${key}.0"]`)?.textContent,
      ).toContain(t('pick.straight'));
    // Each distance names what it leads to, as the source writes it.
    expect(
      slotOf(root, 'nearest')?.querySelector('[data-row="nearest.0"]')
        ?.textContent,
    ).toContain(language === 'ar' ? 'مركز مخترع' : 'INVENTED-Clinic');
    expect(
      slotOf(root, 'station')?.querySelector('[data-row="station.0"]')
        ?.textContent,
    ).toContain('INVENTED-Halt');
    // The two directories: two counts, each its own, and never one sum.
    const counts = slotOf(root, 'places')!.querySelectorAll(
      '[data-row^="places.count."]',
    );
    expect(counts).toHaveLength(2);
    for (const count of counts)
      expect(count.querySelectorAll('[data-fact-chip="value"]')).toHaveLength(
        1,
      );
    expect(slotOf(root, 'places')?.textContent).toContain(
      t('pick.places.note'),
    );
    for (const row of slotOf(root, 'places')!.querySelectorAll(
      '[data-row^="places.pub_place"]',
    ))
      expect(row.textContent).toContain(t('pick.straight'));
  });

  it('T5 a figure of the card opens its source, with the words for its method', async () => {
    const { root } = await mountPage({ language });
    await pressGround(MIDDLE, MIDDLE);
    expect(slotOf(root, 'nearest')).not.toBeNull();
    const chip = slotOf(root, 'nearest')?.querySelector(
      '[data-fact-chip="value"]',
    );
    await press(chip);
    const drawer = root.querySelector('[role="dialog"]');
    expect(drawer).not.toBeNull();
    expect(
      drawer?.querySelector('[data-part="method-words"]')?.textContent,
    ).toBe(`${t('pick.method')} ${t('pick.method.straight_line_distance')}`);
  });

  it('T6 where the exact spot holds little, one sentence says so and the district stands at once', async () => {
    const { service } = serviceWith((answer) => {
      emptyPart(answer, 'building', 'none_here', 'no_outline_here');
      emptyPart(answer, 'plot', 'preparing', 'index_preparing');
      emptyPart(answer, 'zoning', 'no_coverage', 'release_not_mounted');
      emptyPart(answer, 'places', 'no_coverage', 'table_not_released');
    });
    const { root } = await mountPage({ language, service });
    await pressGround(MIDDLE, MIDDLE);
    expect(
      card(root)?.querySelectorAll('[data-part="place-little"]'),
    ).toHaveLength(1);
    expect(
      card(root)?.querySelector('[data-part="place-little"]')?.textContent,
    ).toBe(t('pick.little'));
    // The district is there without another press: no control hides it.
    const district = slotOf(root, 'district');
    expect(district?.closest('details, [hidden]')).toBeNull();
    expect(
      district?.querySelectorAll('[data-fact-chip="value"]').length,
    ).toBeGreaterThan(0);
    // Each gap in its own words.
    const gap = (key: string) => slotOf(root, key)?.querySelector('[data-gap]');
    expect(gap('building')?.textContent).toBe(t('pick.gap.no_outline_here'));
    expect(gap('zoning')?.textContent).toBe(t('pick.gap.release_not_mounted'));
    expect(gap('places')?.textContent).toBe(t('pick.gap.table_not_released'));
    // What is still being prepared says so, and can be asked again.
    const again = gap('plot')?.querySelector('[data-action="place-again"]');
    expect(gap('plot')?.textContent).toBe(
      t('pick.gap.index_preparing') + t('pick.again'),
    );
    const before = service.posted.length;
    await press(again);
    expect(service.posted.slice(before)).toStrictEqual([
      { path: MAKE, body: { ...SPOT, ...FIRST } },
      { path: POINT, body: { area_id: SPOT_ID } },
    ]);
  });

  it('T6 a spot that holds its parts has no such sentence', async () => {
    const { root } = await mountPage({ language });
    await pressGround(MIDDLE, MIDDLE);
    expect(slotOf(root, 'district')).not.toBeNull();
    expect(card(root)?.querySelector('[data-part="place-little"]')).toBeNull();
    expect(card(root)?.querySelector('[data-gap]')).toBeNull();
  });

  it('T6 a price that could not be read is said beside the good one', async () => {
    const { service } = serviceWith((answer) => {
      const district = hereOf(answer).district as unknown as {
        areas: { prices: Record<string, unknown> }[];
      };
      district.areas[0]!.prices.withheld = [
        { reason_key: 'price_basis_unknown' },
      ];
    });
    const { root } = await mountPage({ language, service });
    await pressGround(MIDDLE, MIDDLE);
    const row = slotOf(root, 'district')?.querySelector(
      '[data-row="district.0.price.withheld"]',
    );
    expect(row?.textContent).toContain(t('pick.plot.withheld'));
    expect(
      slotOf(root, 'district')?.querySelector(
        '[data-row="district.0.price.commercial.per_ft2"]',
      ),
    ).not.toBeNull();
  });

  it('T6 no single guide price is said as that, and never as no price', async () => {
    const { service } = serviceWith((answer) => {
      const district = hereOf(answer).district as unknown as {
        fact_ids: string[];
        areas: { prices: Record<string, unknown> }[];
      };
      const gone = new Set([answer.ids.price, answer.ids.published]);
      district.fact_ids = district.fact_ids.filter((id) => !gone.has(id));
      district.areas[0]!.prices = {
        state: 'none_here',
        reason: 'no_single_price_here',
        items: [],
      };
    });
    const { root } = await mountPage({ language, service });
    await pressGround(MIDDLE, MIDDLE);
    const row = slotOf(root, 'district')?.querySelector(
      '[data-row="district.0.price"]',
    );
    expect(row?.querySelector('[data-gap]')?.textContent).toBe(
      t('pick.gap.no_single_price_here'),
    );
    expect(row?.querySelector('[data-fact-chip]')).toBeNull();
  });

  it('T6 an answer with a reason outside the closed list is refused whole', async () => {
    const { service } = serviceWith((answer) => {
      emptyPart(answer, 'plot', 'none_here', 'no_parcel_anywhere');
    });
    const { root } = await mountPage({ language, service });
    await pressGround(MIDDLE, MIDDLE);
    expect(card(root)?.querySelector('[role="alert"]')?.textContent).toBe(
      t('pick.failed'),
    );
    expect(slotKeys(root)).toStrictEqual([]);
    expect(root.querySelector('[data-part="pin"]')).toBeNull();
  });

  it('T8 a question from the card opens the view of its layer with the place kept, and one button leads back', async () => {
    const { root, service } = await mountPage({ language });
    await pressGround(MIDDLE, MIDDLE);
    expect(card(root)?.dataset.phase).toBe('accepted');
    const held = getArea().choice?.answer;
    const offered =
      card(root)!.querySelectorAll<HTMLElement>('[data-question]');
    expect(offered.length).toBeGreaterThan(0);
    expect(offered.length).toBeLessThanOrEqual(4);
    expect(
      card(root)?.querySelector('[data-question=places_nearby]'),
    ).not.toBeNull();
    expect(root.querySelector('[data-topics]')).not.toBeNull();
    const first = offered[0]!;
    const key = first.dataset.question as string;
    expect(first.textContent).toBe(question(key)[`text_${language}`]);
    const before = service.posted.length;
    await press(first);
    expect(
      root.querySelector('.opening-app')?.getAttribute('data-opening-scene'),
    ).toBe('area');
    // The place is still the accepted area, and nothing was typed or asked.
    expect(getArea().areaId).toBe(SPOT_ID);
    expect(getArea().choice?.phase).toBe('accepted');
    expect(root.querySelectorAll('[data-part="pin"]')).toHaveLength(1);
    expect(service.posted.slice(before)).toStrictEqual([]);
    const back = root.querySelectorAll('[data-action="back-to-place"]');
    expect(back).toHaveLength(1);
    expect(back[0]?.textContent).toBe(t('pick.backToPlace'));
    await press(back[0]);
    expect(
      root.querySelector('.opening-app')?.getAttribute('data-opening-scene'),
    ).toBe('opening');
    expect(getArea().choice?.answer).toBe(held);
    expect(slotOf(root, 'district')).not.toBeNull();
    // The card keeps the question that was asked from it.
    const asked = card(root)!.querySelectorAll<HTMLElement>('[data-asked]');
    expect([...asked].map((node) => node.dataset.question)).toStrictEqual([
      key,
    ]);
    expect(asked[0]?.textContent).toContain(t('pick.asked'));
    expect(service.posted.slice(before)).toStrictEqual([]);
  });

  it('T8 a question with an answer page takes the identifier of the place, and Back leads to the card', async () => {
    const { root, service } = await mountPage({
      language,
      table: INVENTED_TABLE,
    });
    await pressGround(MIDDLE, MIDDLE);
    expect(card(root)?.dataset.phase).toBe('accepted');
    const held = getArea().choice?.answer;
    const before = service.posted.length;
    await press(card(root)?.querySelector('[data-question="land_prices"]'));
    expect(root.querySelector('[data-part="answer-page"]')).not.toBeNull();
    expect(seen.props.land_prices?.asked.areaId).toBe(SPOT_ID);
    expect(getArea().areaId).toBe(SPOT_ID);
    await press(root.querySelector('[data-action="answer-back"]'));
    expect(root.querySelector('[data-part="answer-page"]')).toBeNull();
    expect(getArea().choice?.answer).toBe(held);
    expect(slotOf(root, 'district')).not.toBeNull();
    expect(
      card(root)?.querySelector('[data-question="land_prices"][data-asked]'),
    ).not.toBeNull();
    expect(service.posted.slice(before)).toStrictEqual([]);
  });

  it('T8 a typed question keeps the place too', async () => {
    const { root, service } = await mountPage({
      language,
      table: INVENTED_TABLE,
    });
    await pressGround(MIDDLE, MIDDLE);
    const before = service.posted.length;
    const field = screen.getByRole('searchbox');
    fireEvent.change(field, {
      target: { value: question('land_prices')[`text_${language}`] },
    });
    await act(async () => {
      fireEvent.submit(field.closest('form')!);
    });
    await flush();
    await press(root.querySelector('[data-choice="land_prices"]'));
    expect(root.querySelector('[data-part="answer-page"]')).not.toBeNull();
    expect(seen.props.land_prices?.asked.areaId).toBe(SPOT_ID);
    expect(service.posted.slice(before)).toStrictEqual([]);
  });

  it('T10 Back leaves the first place for the opening, and Escape does the same', async () => {
    const { root } = await mountPage({ language });
    for (const leave of [
      () => press(card(root)?.querySelector('[data-action="place-back"]')),
      async () => {
        await act(async () => {
          fireEvent.keyDown(card(root)!, { key: 'Escape' });
        });
      },
    ]) {
      await pressGround(MIDDLE, MIDDLE);
      expect(card(root)?.dataset.phase).toBe('accepted');
      expect(
        card(root)?.querySelector('[data-action="place-back"]')?.textContent,
      ).toBe(t('pick.back'));
      await leave();
      expect(card(root)).toBeNull();
      expect(getArea().choice).toBeUndefined();
      expect(root.querySelector('[data-part="pin"]')).toBeNull();
      expect(root.querySelector('.public-opening h1')?.textContent).toContain(
        t('atlas.opening'),
      );
    }
  });

  it('T10 Escape gives up a choice on its way, and its late answer changes nothing', async () => {
    const service = placeService({ manual: true });
    const { root } = await mountPage({ language, service });
    await pressGround(MIDDLE, MIDDLE);
    expect(card(root)?.dataset.phase).toBe('pending');
    await act(async () => {
      fireEvent.keyDown(card(root)!, { key: 'Escape' });
    });
    expect(card(root)).toBeNull();
    await act(async () => {
      service.letGo();
    });
    await flush();
    expect(card(root)).toBeNull();
    expect(getArea().choice).toBeUndefined();
    expect(root.querySelector('[data-part="pin"]')).toBeNull();
  });

  it('T10 Start over clears the place, its answer, its kept question and a request on its way', async () => {
    const service = placeService();
    const { root } = await mountPage({ language, service });
    await pressGround(MIDDLE, MIDDLE);
    expect(card(root)?.dataset.phase).toBe('accepted');
    await press(card(root)?.querySelector('[data-question]'));
    await press(root.querySelector('[data-action="back-to-place"]'));
    expect(card(root)?.querySelector('[data-asked]')).not.toBeNull();
    // Another reach is on its way when the visitor starts over.
    service.state.manual = true;
    await press(card(root)?.querySelector('[data-reach="walk-a"]'));
    expect(service.waiting).toBe(1);
    await press(root.querySelector('[data-control="reset"]'));
    expect(card(root)).toBeNull();
    await act(async () => {
      service.letGo();
    });
    await flush();
    expect(card(root)).toBeNull();
    expect(getArea().choice).toBeUndefined();
    expect(getArea().areaId).toBeUndefined();
    expect(root.querySelector('[data-part="pin"]')).toBeNull();
    // A new place starts with no question kept.
    service.state.manual = false;
    await pressGround(MIDDLE, MIDDLE);
    expect(card(root)?.dataset.phase).toBe('accepted');
    expect(card(root)?.querySelector('[data-asked]')).toBeNull();
  });

  it('T10 an answer of another release clears the choice with the sentence for a changed release', async () => {
    const service = placeService({ release: 'rel_INVENTED_other' });
    const { root } = await mountPage({ language, service });
    await pressGround(MIDDLE, MIDDLE);
    expect(card(root)).toBeNull();
    expect(getArea().choice).toBeUndefined();
    expect(
      root.querySelector('.release-update [role="status"]')?.textContent,
    ).toBe(t('opening.updated'));
    const before = service.posted.length;
    await pressGround(MIDDLE, MIDDLE);
    expect(service.posted).toHaveLength(before);
  });

  it('T12 after a whole walk no coordinate and no identifier stands outside the body of a request', async () => {
    const spies = (['log', 'info', 'warn', 'error', 'debug'] as const).map(
      (name) => vi.spyOn(console, name).mockImplementation(() => undefined),
    );
    const { root, service } = await mountPage({
      language,
      table: INVENTED_TABLE,
    });
    await pressGround(MIDDLE, MIDDLE);
    expect(card(root)?.dataset.phase).toBe('accepted');
    await press(card(root)?.querySelector('[data-reach="drive-b"]'));
    await press(slotOf(root, 'nearest')?.querySelector('[data-fact-chip]'));
    expect(root.querySelector('[role="dialog"]')).not.toBeNull();
    await press(root.querySelector('.drawer-close'));
    await press(card(root)?.querySelector('[data-question="land_prices"]'));
    await press(root.querySelector('[data-action="answer-back"]'));
    await pressGround(96, 224);
    await press(card(root)?.querySelector('[data-action="second-compare"]'));
    await press(card(root)?.querySelector('[data-action="second-change"]'));
    await press(card(root)?.querySelector('[data-action="place-back"]'));
    const walked = () =>
      [
        location.href,
        document.title,
        JSON.stringify(history.state),
        JSON.stringify({ ...localStorage }),
        JSON.stringify({ ...sessionStorage }),
        ...spies.flatMap((spy) => spy.mock.calls.flat().map(String)),
        ...service.chainPaths,
      ].join('\n');
    expect(walked()).not.toMatch(POINT_TEXT);
    await press(root.querySelector('[data-control="reset"]'));
    expect(walked()).not.toMatch(POINT_TEXT);
    // The point and the identifier went out, in the body of the two requests.
    expect(service.posted.length).toBeGreaterThan(6);
    for (const { path, body } of service.posted) {
      expect(path).not.toMatch(POINT_TEXT);
      expect(JSON.stringify(body)).toMatch(POINT_TEXT);
    }
    expect(getArea().choice).toBeUndefined();
  });
});

/** The closed reasons for which a part may say that it holds nothing. */
const REASONS = [
  'no_outline_here',
  'outlines_not_released',
  'no_parcel_here',
  'no_zoning_here',
  'table_not_released',
  'release_not_mounted',
  'row_withheld',
  'index_preparing',
  'no_listed_place_in_reach',
  'places_snapshot_absent',
  'no_district_here',
  'no_municipality_here',
  'rows_empty',
  'no_single_price_here',
  'no_recorded_sale_here',
  'no_census_row_here',
  'no_licence_row_here',
  'no_permit_row_here',
  'no_population_row_here',
] as const;

it.each(REASONS)(
  'T6 the gap %s has words of its own in both languages',
  (reason) => {
    const key: StringKey = `pick.gap.${reason}`;
    expect(() => text('en', key)).not.toThrow();
    expect(() => text('ar', key)).not.toThrow();
    const english = text('en', key);
    const arabic = text('ar', key);
    expect(english).not.toBe('');
    expect(arabic).not.toBe('');
    expect(arabic).not.toBe(english);
    expect(arabic).toMatch(/\p{Script=Arabic}/u);
    expect(english).not.toMatch(/\p{Nd}|\p{Script=Arabic}/u);
    expect(arabic).not.toMatch(/\p{Nd}/u);
  },
);

it('T6 nothing here, not covered, still being prepared and not read never share their words', () => {
  expect(() => text('en', 'pick.gap.no_parcel_here')).not.toThrow();
  for (const language of LANGUAGES) {
    const words = (
      [
        'no_parcel_here',
        'table_not_released',
        'index_preparing',
        'release_not_mounted',
        'no_single_price_here',
      ] as const
    ).map((reason) => text(language, `pick.gap.${reason}`));
    expect(new Set(words).size).toBe(words.length);
  }
  expect(text('en', 'pick.gap.no_single_price_here')).not.toMatch(/no price/iu);
});
