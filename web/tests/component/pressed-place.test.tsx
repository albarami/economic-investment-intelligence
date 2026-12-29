// @vitest-environment jsdom
/**
 * The card of a pressed place on the mounted opening (S3-T31, S3-T32). The
 * map, the two searchable lists, the service and every answer are invented.
 */
import { act, cleanup, fireEvent, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { text, type Language, type StringKey } from '../../src/i18n';
import { ask, getTurns, startOver } from '../../src/journeys/answer/turns';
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
  addRange,
  credit,
  powerAt,
  areaIdOf,
  emptyPart,
  hereOf,
  MARK_SPOT,
  placeService,
  SECOND_SPOT,
  SPOT,
  THIRD_SPOT,
  spotAnswer,
  withoutZoneRows,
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

async function findCentre(root: ParentNode) {
  const field = screen.getByRole('combobox');
  fireEvent.change(field, { target: { value: 'Zuhra' } });
  await act(async () => {
    fireEvent.submit(field.closest('form')!);
  });
  await flush();
  expect(root.querySelector('[data-local-hit]')).not.toBeNull();
  fireEvent.keyDown(field, { key: 'ArrowDown' });
  expect(root.querySelector('[data-mark]')).not.toBeNull();
  await press(root.querySelector('[data-mark]'));
}

function expectCentre(root: ParentNode, present: boolean) {
  for (const selector of [
    '.opening-feature',
    '[data-mark="health_centres"]',
    '.opening-legend',
    '.stage-credits [data-source="health_centres"]',
  ])
    expect(root.querySelectorAll(selector), selector).toHaveLength(
      present ? 1 : 0,
    );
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
    await press(screen.getByRole('combobox'));
    expect(service.posted).toStrictEqual([]);
    expect(card(root)).toBeNull();
    await pressGround(MIDDLE, MIDDLE);
    expect(service.posted.map((sent) => sent.path)).toStrictEqual([
      MAKE,
      POINT,
    ]);
  });

  it.each(['press', 'Enter', 'find'])(
    'one place stays after %s and the new control keeps focus',
    async (action) => {
      const { root } = await mountPage({ language });
      if (action === 'find') {
        await pressGround(MIDDLE, MIDDLE);
        expect(card(root)?.dataset.phase).toBe('accepted');
        await findCentre(root);
        expect(card(root)).toBeNull();
        expect(
          root.querySelector('[data-part="pin"], [data-part="outline"]'),
        ).toBeNull();
        expect(getArea().choice).toBeUndefined();
        expectCentre(root, true);
        expect(document.activeElement).toBe(
          root.querySelector('.opening-feature [data-close]'),
        );
        return;
      }
      await findCentre(root);
      expectCentre(root, true);
      if (action === 'press') await pressGround(MIDDLE, MIDDLE);
      else {
        const target = root.querySelector<HTMLElement>(
          '[data-part="place-target"]',
        )!;
        target.focus();
        fireEvent.keyDown(target, { key: 'Enter' });
        await flush();
      }
      expectCentre(root, false);
      expect(root.querySelectorAll('[data-part="place-card"]')).toHaveLength(1);
      expect(getArea().choice?.centre).toStrictEqual(SPOT);
      expect(document.activeElement).toBe(card(root)?.querySelector('h1'));
    },
  );

  it('T3 sales scope appears once before both sales rows', async () => {
    const { service } = serviceWith((answer) => {
      const district = hereOf(answer).district as unknown as {
        areas: { sales: { items: Record<string, string>[] } }[];
        fact_ids: string[];
      };
      const median = answer.book.add(
        'pub_property_sale',
        'district_sale',
        350,
        'qar',
        '2024',
      );
      const count = answer.book.add(
        'pub_property_sale',
        'district_sale_count',
        17,
        'count',
        '2024',
      );
      district.fact_ids.push(median, count);
      district.areas[0]!.sales.items.push({
        property_type: 'INVENTED-use',
        median_fact_id: median,
        count_fact_id: count,
      });
    });
    const { root } = await mountPage({ language, service });
    await pressGround(MIDDLE, MIDDLE);
    const area = slotOf(root, 'district')!;
    const rows = area.querySelectorAll('[data-row^="district.0.sale."]');
    expect(rows).toHaveLength(2);
    const wording =
      language === 'en'
        ? 'Sales of empty land are counted here together with sales of buildings.'
        : 'تُحتسب هنا مبيعات الأراضي الفضاء مع مبيعات المباني.';
    expect(area.textContent!.split(wording)).toHaveLength(2);
    const first = rows[0]!.querySelector('[data-fact-chip="value"]')!;
    expect(screen.getByText(wording).compareDocumentPosition(first)).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING,
    );
  });

  it('T3 sales scope is absent when the district has no sales', async () => {
    const { service } = serviceWith((answer) => {
      const district = hereOf(answer).district!;
      const areas = district.areas as { sales: unknown }[];
      areas[0]!.sales = {
        state: 'none_here',
        reason: 'no_recorded_sale_here',
        items: [],
      };
      district.fact_ids = (district.fact_ids as string[]).filter(
        (id) => id !== answer.ids.median && id !== answer.ids.deals,
      );
    });
    const { root } = await mountPage({ language, service });
    await pressGround(MIDDLE, MIDDLE);
    const area = slotOf(root, 'district')!;
    expect(area.textContent).toContain(t('pick.gap.no_recorded_sale_here'));
    expect(area.textContent).not.toContain(
      language === 'en'
        ? 'Sales of empty land are counted here together with sales of buildings.'
        : 'تُحتسب هنا مبيعات الأراضي الفضاء مع مبيعات المباني.',
    );
  });

  it('T5 licence source explains the sum', async () => {
    const { root } = await mountPage({ language });
    await pressGround(MIDDLE, MIDDLE);
    await press(
      slotOf(root, 'municipality')?.querySelector(
        '[data-row="municipality.0.licences.held"] [data-fact-chip="value"]',
      ),
    );
    const method = root.querySelector(
      '[role="dialog"] [data-part="method-words"]',
    );
    expect(method?.textContent).toContain(
      language === 'en'
        ? 'We add the active licences of all activities in this municipality. One certificate can count more than once if it names several activities.'
        : 'نجمع الرخص السارية لكل الأنشطة في هذه البلدية. وقد تُحسب الشهادة الواحدة أكثر من مرة إذا شملت عدة أنشطة.',
    );
  });

  it('the licence heading counts all activities and uses the licence unit', async () => {
    const { root } = await mountPage({ language });
    await pressGround(MIDDLE, MIDDLE);
    const row = slotOf(root, 'municipality')?.querySelector(
      '[data-row="municipality.0.licences.held"]',
    );
    expect(row?.textContent).toContain(
      language === 'en'
        ? 'Active licences added over all activities'
        : 'مجموع الرخص السارية لكل الأنشطة',
    );
    expect(t('pick.unit.licences')).toBe(
      language === 'en' ? 'licences' : 'رخص',
    );
  });

  it('T3 a mark opens its detail with one button, which chooses its published position and name', async () => {
    const { root, service } = await mountPage({ language });
    await findCentre(root);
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

  it('T3 shows the older card without an electricity section', async () => {
    const { service, answers } = serviceWith(withoutZoneRows);
    const { root } = await mountPage({ language, service });
    await pressGround(MIDDLE, MIDDLE);
    const place = card(root)!;
    expect(place.dataset.phase).toBe('accepted');
    expect(place.querySelector('[role="alert"]')).toBeNull();
    expect(slotOf(root, 'multiple')).toBeNull();
    expect(place.textContent).not.toContain(
      t('layers.name.zone_electricity_growth'),
    );
    expect(place.textContent).not.toContain(
      t('layers.not_ranked.missing_input'),
    );
    const { payload, facts } = answers[0]!.body;
    expect(slotKeys(root)).toStrictEqual(
      payload.here.order.filter(
        (key) => key !== 'land_price' && key !== 'multiple',
      ),
    );
    const figures = place.querySelectorAll<HTMLElement>(
      '[data-fact-chip="value"]',
    );
    expect([...figures].map((chip) => chip.dataset.factId).sort()).toEqual(
      facts.map((fact) => fact.fact_id).sort(),
    );
  });

  it('T5 the card shows every part in the order of the service, each with its words, date and source', async () => {
    const { service, answers } = serviceWith((answer) => {
      powerAt(answer, [1.4]);
      // Another order than the page would choose for itself.
      const here = hereOf(answer) as unknown as { order: string[] };
      here.order = [...here.order].reverse();
    });
    const { root } = await mountPage({ language, service });
    await pressGround(MIDDLE, MIDDLE);
    expect(answers).toHaveLength(1);
    const sent = (
      hereOf(answers[0]!) as unknown as { order: string[] }
    ).order.filter((key) => key !== 'land_price');
    expect(sent[0]).toBe('multiple');
    expect(sent[1]).toBe('municipality');
    expect(slotKeys(root)).toStrictEqual(sent);
    for (const key of sent) {
      const part = slotOf(root, key)!;
      expect(part.querySelector('h2')?.textContent).toBe(
        t(
          key === 'multiple'
            ? 'layers.name.zone_electricity_growth'
            : (`pick.${key}.title` as StringKey),
        ),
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

  it.each(['different', 'same', 'outside'])(
    'T10 published ground %s',
    async (kind) => {
      const { service } = serviceWith((answer) => {
        const here = hereOf(answer);
        const holder = (here.district!.areas as Record<string, unknown>[])[0]!;
        const other = {
          key: 'district:INVENTED-elsewhere',
          name_segments: [{ kind: 'plain', text: 'INVENTED-Elsewhere' }],
          name_ar: [{ kind: 'plain', text: 'حي مخترع' }],
        };
        if (kind !== 'same') {
          if (here.land_price)
            Object.assign(here.land_price, other, {
              keys: [other.key],
              outlines_disagree: [other],
            });
          if (kind === 'outside')
            Object.assign(here.district!, {
              state: 'none_here',
              reason: 'no_district_here',
              keys: [],
              fact_ids: [],
              areas: [],
            });
        } else expect(holder.key).toBeTruthy();
      });
      const { root } = await mountPage({ language, service });
      await pressGround(MIDDLE, MIDDLE);
      const panel = slotOf(root, 'district')!;
      expect(panel).not.toBeNull();
      const content = panel.textContent!;
      const ar = language === 'ar';
      const own = ar
        ? 'نُشر هذا السعر لـحي مخترع.'
        : 'This price is published for INVENTED-Elsewhere.';
      const warning = ar
        ? 'تختلف حدود حي مخترع بين خريطتين منشورتين. وتُنشر مبيعات الحي من دون حدود، فلا يمكن نسبتها إلى هذه النقطة.'
        : 'Two published outlines of INVENTED-Elsewhere disagree. Its sales are published without an outline and cannot be assigned to this spot.';
      expect.soft(content.includes(own), own).toBe(kind !== 'same');
      expect.soft(content.includes(warning), warning).toBe(kind !== 'same');
      if (kind === 'different')
        expect(content.indexOf(warning)).toBeLessThan(
          content.indexOf(t('pick.district.sales')),
        );
    },
  );

  it('T6 a price that could not be read is said beside the good one', async () => {
    const { service } = serviceWith((answer) => {
      hereOf(answer).land_price!.withheld = [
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
      const here = hereOf(answer);
      here.land_price = {
        ...here.land_price,
        fact_ids: [],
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

  it('T2 reads both ends and opens the source of each price in its own unit', async () => {
    let range: ReturnType<typeof addRange>;
    const { service } = serviceWith((answer) => {
      range = addRange(answer);
    });
    const { root } = await mountPage({ language, service });
    await pressGround(MIDDLE, MIDDLE);
    const rows = [
      ...(slotOf(root, 'district')?.querySelectorAll(
        '[data-row^="district.0.price."]',
      ) ?? []),
    ];
    expect(rows.map((row) => row.getAttribute('data-row'))).toEqual([
      'district.0.price.commercial.per_ft2',
      'district.0.price.ResidentialPrices.per_ft2',
    ]);
    const row = rows[1]!;
    expect(row.querySelector('.place-name')?.textContent).toContain(
      t('layers.guide.homes'),
    );
    expect(row.textContent).toContain(t('pick.district.where'));
    expect(row.textContent).toContain(t('layers.guide.range'));
    const years = row.querySelectorAll('[data-kind="calendar_year"]');
    expect(years).toHaveLength(1);
    expect(years[0]?.textContent).toBe('2023');
    const pair = row.querySelector('.guide-range');
    expect(pair?.getAttribute('dir')).toBe('ltr');
    expect(pair?.getAttribute('aria-label')).toBe(t('layers.guide.range'));
    const ends = [...row.querySelectorAll('.guide-limit')];
    expect(ends.map((end) => end.querySelector('strong')?.textContent)).toEqual(
      [t('layers.guide.low'), t('layers.guide.high')],
    );
    for (const end of ends) {
      expect(end.textContent).toContain(t('layers.guide.publishedLimit'));
      expect(
        [...end.querySelectorAll('.chip-unit')].map((unit) => unit.textContent),
      ).toEqual([t('unit.qar_per_m2'), t('unit.qar_per_ft2')]);
    }
    const chips = [...row.querySelectorAll('[data-fact-chip="value"]')];
    const ids = [
      range!.low_fact_id,
      range!.published_low_fact_id,
      range!.high_fact_id,
      range!.published_high_fact_id,
    ];
    expect(chips.map((chip) => chip.getAttribute('data-fact-id'))).toEqual(ids);
    for (const [index, chip] of chips.entries()) {
      await press(chip);
      const drawer = root.querySelector('[role="dialog"]');
      expect(drawer?.getAttribute('data-fact-id')).toBe(ids[index]);
      expect(drawer?.textContent).toContain(
        credit('pub_land_price').datasetOrPage,
      );
      await press(drawer?.querySelector('.drawer-close'));
    }
  });

  it('T2 keeps a metre pair with the guide district when the card district differs', async () => {
    const { service } = serviceWith((answer) => {
      addRange(answer, 'commercial', 'per_m2');
      const area = (
        hereOf(answer).district!.areas as Record<string, unknown>[]
      )[0]!;
      area.key = 'district:INVENTED-elsewhere';
    });
    const { root } = await mountPage({ language, service });
    await pressGround(MIDDLE, MIDDLE);
    const district = slotOf(root, 'district');
    const row = district?.querySelector(
      '[data-row="district.0.price.commercial.per_m2"]',
    );
    expect(row?.querySelectorAll('[data-fact-chip="value"]')?.length).toBe(2);
    expect(row?.querySelector('.guide-range')?.textContent).not.toContain(
      t('layers.guide.publishedLimit'),
    );
    expect(
      district?.querySelector('[data-row^="pick.district.priceFor."]')
        ?.textContent,
    ).toContain(
      language === 'en' ? 'INVENTED-District one' : 'منطقة مخترعة one',
    );
  });

  it('T2 withholds the whole pair when a source cannot be loaded', async () => {
    const { service } = serviceWith((answer) => {
      const range = addRange(answer);
      answer.book.chains.delete(range.published_high_fact_id!);
    });
    const { root } = await mountPage({ language, service });
    await pressGround(MIDDLE, MIDDLE);
    const row = slotOf(root, 'district')?.querySelector(
      '[data-row="district.0.price.ResidentialPrices.per_ft2"]',
    );
    expect(row).toBeTruthy();
    expect(row?.textContent).toContain(t('drawer.missing'));
    expect(row?.querySelector('[data-fact-chip="value"]')).toBeNull();
    expect(slotOf(root, 'nearest')).not.toBeNull();
  });

  it.each(['point', 'layer'] as const)(
    'T5 shows the named whole zone with both years and the %s source',
    async (binding) => {
      const { service, answers } = serviceWith((answer) => {
        powerAt(answer, [1.3], binding);
      });
      const { root } = await mountPage({ language, service });
      await pressGround(MIDDLE, MIDDLE);
      const part = slotOf(root, 'multiple');
      expect(part).not.toBeNull();
      expect(part?.querySelector('h2')?.textContent).toBe(
        t('layers.name.zone_electricity_growth'),
      );
      expect(part?.textContent).toContain(t('pick.method.zone_electricity'));
      const line = part?.querySelector('.place-row');
      expect(line?.textContent).toContain(
        language === 'en' ? 'INVENTED-Zone A' : 'منطقة تجريبية ب',
      );
      expect(line?.textContent).toContain(t('pick.zone.whole'));
      expect(line?.textContent).toContain('2021 – 2025');
      expect(
        part?.querySelectorAll('[data-kind="calendar_year"]'),
      ).toHaveLength(2);
      expect(part?.textContent).not.toContain(t('pick.zone.border'));
      const id = answers[0]!.body.payload.multiple[0]!.fact_id;
      const chip = line?.querySelector('[data-fact-chip="value"]');
      expect(chip?.getAttribute('data-fact-id')).toBe(id);
      expect(chip?.textContent).toContain('1.3');
      expect(chip?.textContent).toContain('×');
      const source = credit('pub_zone_utility');
      const inside =
        /\b(ratio|ranked|multiple|series|proxy)\b|المضاعف المرتب/iu;
      expect(part?.textContent).not.toMatch(inside);
      const creditLine = part?.querySelector('[data-source]');
      expect(creditLine?.textContent).toContain(source.publisher);
      expect(creditLine?.textContent).toContain(source.datasetOrPage);
      expect(creditLine?.textContent).not.toContain(
        credit('zone').datasetOrPage,
      );
      await press(chip);
      const drawer = root.querySelector('[role="dialog"]');
      expect(drawer?.getAttribute('data-fact-id')).toBe(id);
      expect(drawer?.textContent).toContain(source.publisher);
      expect(drawer?.textContent).toContain(source.datasetOrPage);
      expect(drawer?.textContent).toContain(t('pick.method.power'));
      expect(drawer?.textContent).toContain('2021 – 2025');
      expect(drawer?.textContent).not.toMatch(inside);
    },
  );

  it('T5 a missing zone proof leaves the name and withholds the years and figure', async () => {
    const { service } = serviceWith((answer) => {
      const [id] = powerAt(answer, [1.7]);
      answer.book.chains.delete(id!);
    });
    const { root } = await mountPage({ language, service });
    await pressGround(MIDDLE, MIDDLE);
    const part = slotOf(root, 'multiple');
    expect(part).not.toBeNull();
    expect(part?.textContent).toContain(
      language === 'en' ? 'INVENTED-Zone A' : 'منطقة تجريبية ب',
    );
    expect(part?.textContent).toContain(t('drawer.missing'));
    expect(
      part?.querySelector(
        '[data-fact-chip="value"],[data-kind="calendar_year"]',
      ),
    ).toBeNull();
  });

  it('T5 credits electricity alone when the source table also holds water', async () => {
    const { service } = serviceWith((answer) => {
      const [id] = powerAt(answer, [1.3]);
      const chain = answer.book.chains.get(id!)!;
      const sources = ['util_water', 'util_elec'].map((key) => ({
        ...credit(key),
        sourceId: key,
        publisherPage: null,
      }));
      chain.sources = sources;
      (chain.lineage as Record<string, unknown>).sourceIds = sources.map(
        (row) => row.sourceId,
      );
    });
    const { root } = await mountPage({ language, service });
    await pressGround(MIDDLE, MIDDLE);
    const part = slotOf(root, 'multiple');
    expect(part).not.toBeNull();
    expect(part?.textContent).toContain(credit('util_elec').publisher);
    expect(part?.textContent).not.toContain(credit('util_water').publisher);
  });

  it('T5 on a border names each zone beside its own figure in the order of the answer', async () => {
    const { service, answers } = serviceWith((answer) => {
      powerAt(answer, [1.2, 2.4]);
      const payload = answer.body.payload;
      payload.multiple.reverse();
      delete (payload.zone.outlines[1] as Record<string, unknown>).name_ar;
      payload.here.order.splice(2, 0, payload.here.order.pop()!);
    });
    const { root } = await mountPage({ language, service });
    await pressGround(MIDDLE, MIDDLE);
    expect(slotKeys(root)[2]).toBe('multiple');
    const part = slotOf(root, 'multiple')!;
    expect(part.textContent!.split(t('pick.zone.border'))).toHaveLength(2);
    const rows = [...part.querySelectorAll('.place-row')];
    expect(rows).toHaveLength(2);
    for (const [index, row] of rows.entries()) {
      const { multiple, zone } = answers[0]!.body.payload;
      const id = multiple.find(
        (m) => m.zone_key === zone.outlines[index]!.feature_id,
      )!.fact_id;
      expect(row.textContent).toContain(
        index === 1
          ? 'INVENTED-Zone B'
          : language === 'en'
            ? 'INVENTED-Zone A'
            : 'منطقة تجريبية ب',
      );
      expect(
        row
          .querySelector('[data-fact-chip="value"]')
          ?.getAttribute('data-fact-id'),
      ).toBe(id);
      expect(row.textContent).toContain('2021 – 2025');
    }
  });

  it.each(['missing_input', 'below_ranking_floor', 'no_denominator'] as const)(
    'T5 keeps the name and reason for %s without a figure',
    async (reason) => {
      const { service } = serviceWith((answer) => {
        powerAt(answer, [reason]);
      });
      const { root } = await mountPage({ language, service });
      await pressGround(MIDDLE, MIDDLE);
      const part = slotOf(root, 'multiple');
      expect(part).not.toBeNull();
      expect(part?.textContent).toContain(
        language === 'en' ? 'INVENTED-Zone A' : 'منطقة تجريبية ب',
      );
      expect(part?.textContent).toContain(t(`layers.not_ranked.${reason}`));
      expect(
        part?.querySelector(
          '[data-fact-chip="value"],[data-kind="calendar_year"]',
        ),
      ).toBeNull();
      expect(part?.textContent).not.toContain(
        t('pick.method.zone_electricity'),
      );
    },
  );

  it.each(['no_zone', 'no_coverage'] as const)(
    'T5 one sentence for %s without a figure',
    async (state) => {
      const { service } = serviceWith((answer) => {
        const payload = answer.body.payload;
        Object.assign(payload.zone, { state, outlines: [] });
        payload.multiple = [];
      });
      const { root } = await mountPage({ language, service });
      await pressGround(MIDDLE, MIDDLE);
      const part = slotOf(root, 'multiple');
      expect(part).not.toBeNull();
      expect(part?.querySelectorAll('p')).toHaveLength(1);
      expect(part?.querySelector('p')?.textContent).toBe(
        t(`pick.zone.${state}`),
      );
      expect(part?.querySelector('[data-fact-chip]')).toBeNull();
    },
  );

  it('opens the legacy published range from the price row for the same spot', async () => {
    const { service } = serviceWith((answer) => {
      const price = hereOf(answer).land_price!;
      answer.body.facts = answer.body.facts.filter(
        (fact) => !(price.fact_ids as string[]).includes(fact.fact_id),
      );
      Object.assign(price, {
        state: 'none_here',
        reason: 'range_published',
        fact_ids: [],
        items: [],
      });
    });
    const { root } = await mountPage({
      language,
      service,
      table: INVENTED_TABLE,
    });
    await pressGround(MIDDLE, MIDDLE);
    expect(card(root)?.dataset.phase).toBe('accepted');
    const row = slotOf(root, 'district')!.querySelector(
      '[data-row="district.0.price"]',
    );
    expect(
      row?.querySelector('[data-gap="range_published"]')?.textContent,
    ).toContain(
      language === 'en'
        ? 'The guide publishes a lower and an upper price here.'
        : 'ينشر الدليل سعرًا أدنى وسعرًا أعلى هنا.',
    );
    expect(row?.querySelector('[data-fact-chip]')).toBeNull();
    expect(row?.textContent).not.toMatch(/\p{Nd}/u);
    const button = row?.querySelector('button[data-action="place-prices"]');
    expect(button?.textContent).toBe(t('pick.pricesMap'));
    await press(button);
    expect(root.querySelector('[data-part="answer-page"]')).not.toBeNull();
    expect(seen.props.land_prices?.asked.areaId).toBe(SPOT_ID);
    expect(getArea().areaId).toBe(SPOT_ID);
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

  it.each(['before', 'after', 'new release', 'settled'])(
    'Back to a place with its original reply %s',
    async (when) => {
      const service = placeService({ manual: true });
      const { root } = await mountPage({
        language,
        service,
        table: { places_nearby: INVENTED_TABLE.land_prices! },
      });
      async function reply(index = 0) {
        service.letGo(index);
        await flush();
      }
      await pressGround(MIDDLE, MIDDLE);
      await reply();
      expect(status(root)).toBe(t('pick.reading'));
      if (when === 'settled') await reply();
      const held = getArea().choice?.answer;
      await press(card(root)?.querySelector('[data-question="places_nearby"]'));
      expect(root.querySelector('[data-part="answer-page"]')).not.toBeNull();
      if (when === 'before') await reply();
      if (when === 'new release') service.state.release = 'rel_other';
      const count = service.posted.length;
      await press(root.querySelector('[data-action="answer-back"]'));
      if (when === 'settled') {
        expect(service.posted).toHaveLength(count);
        expect(getArea().choice?.answer).toBe(held);
      } else {
        expect(service.posted.slice(count)).toStrictEqual([
          { path: MAKE, body: { ...SPOT, ...FIRST } },
        ]);
        await reply(service.waiting - 1);
        if (when === 'new release') {
          await reply();
          expect(card(root)).toBeNull();
          expect(root.textContent).toContain(t('opening.updated'));
          return;
        }
        expect(status(root)).toBe(t('pick.reading'));
        await reply(service.waiting - 1);
        const current = getArea().choice?.answer;
        expect(current?.read.kind).toBe('held');
        if (when === 'after') {
          await reply();
          expect(getArea().choice?.answer).toBe(current);
        }
      }
      expect(service.waiting).toBe(0);
      expect(status(root)).toBe('');
      expect(slotOf(root, 'district')).not.toBeNull();
      expect(
        card(root)?.querySelector(
          '[data-question="places_nearby"][data-asked]',
        ),
      ).not.toBeNull();
    },
  );

  it('Back through a past question resumes its card without adding another turn', async () => {
    const service = placeService({ manual: true });
    const { root } = await mountPage({
      language,
      service,
      table: INVENTED_TABLE,
    });
    await pressGround(MIDDLE, MIDDLE);
    service.letGo();
    await flush();
    await press(card(root)?.querySelector('[data-question="land_prices"]'));
    act(() => ask({ key: 'people_by_hour', values: {} }));
    expect(getTurns().past).toHaveLength(1);
    const back = () => press(root.querySelector('[data-action="answer-back"]'));
    await back();
    async function finish() {
      while (service.waiting) {
        service.letGo(service.waiting - 1);
        await flush();
      }
      expect(getArea().choice?.answer?.read.kind).toBe('held');
    }
    await finish();
    expect(getTurns().present?.asked).toMatchObject({
      key: 'land_prices',
      areaId: SPOT_ID,
    });
    expect(getTurns().past).toHaveLength(0);
    await back();
    await finish();
    expect(getTurns().present).toBeNull();
    expect(
      card(root)?.querySelector('[data-question="land_prices"][data-asked]'),
    ).not.toBeNull();
  });

  it('T6 T8 a ready question after a missed search keeps the place too', async () => {
    const { root, service } = await mountPage({
      language,
      table: INVENTED_TABLE,
    });
    await pressGround(MIDDLE, MIDDLE);
    const before = service.posted.length;
    const field = screen.getByRole('combobox');
    fireEvent.change(field, {
      target: { value: question('land_prices')[`text_${language}`] },
    });
    await act(async () => {
      fireEvent.submit(field.closest('form')!);
    });
    await flush();
    expect(root.querySelector('[data-choice]')).toBeNull();
    expect(field).toHaveProperty(
      'value',
      question('land_prices')[`text_${language}`],
    );
    expect(document.activeElement).toBe(field);
    expect(screen.queryByText(t('draw.noMatch'))).not.toBeNull();
    expect(screen.queryByText(t('atlas.list'))).not.toBeNull();
    expect(
      root.querySelector('nav[aria-label="' + t('opening.examples') + '"]'),
    ).not.toBeNull();
    await press(card(root)?.querySelector('[data-question=land_prices]'));
    expect(root.querySelector('[data-part="answer-page"]')).not.toBeNull();
    expect(seen.props.land_prices?.asked.areaId).toBe(SPOT_ID);
    expect(service.posted.slice(before)).toStrictEqual([]);
  });

  it('T8 card after a hotel plan starts outside that plan', async () => {
    const { root } = await mountPage({ language });
    await press(root.querySelector('button[data-question=hotel_season]'));
    expect(root.querySelector('[data-check]')?.getAttribute('data-check')).toBe(
      'atlas.check.hotels',
    );
    await press(root.querySelector('[data-action=answer-back]'));
    await pressGround(MIDDLE, MIDDLE);
    const keys = [
      ...card(root)!.querySelectorAll<HTMLElement>('[data-question]'),
    ].map((b) => b.dataset.question);
    expect(keys).toContain('land_prices');
    for (const key of keys) {
      await press(card(root)?.querySelector('[data-question=' + key + ']'));
      expect(getTurns().present?.asked.areaId).toBe(SPOT_ID);
      expect(root.textContent).not.toContain(t('answer.would.method'));
      if (key !== 'hotel_season') {
        expect(
          root.querySelector('[data-check]')?.getAttribute('data-check'),
        ).not.toBe('atlas.check.hotels');
        expect(root.querySelector('[data-next=hotel_season]')).toBeNull();
      }
      await press(
        root.querySelector(
          '[data-action=back-to-place],[data-action=answer-back]',
        ),
      );
      expect(card(root)?.dataset.phase).toBe('accepted');
    }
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
  'no_price_outline_here',
  'price_outlines_meet',
  'no_single_price_here',
  'range_published',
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
        'range_published',
      ] as const
    ).map((reason) => text(language, `pick.gap.${reason}`));
    expect(new Set(words).size).toBe(words.length);
  }
  expect(text('en', 'pick.gap.no_single_price_here')).not.toMatch(/no price/iu);
});

// Each row lists the actions the page does not offer. Compare includes
// pressing a second spot to get the offer. A release is seen on the next
// reply, so when nothing is loading we request a spot or another reach.
type State =
  'empty' | 'area' | 'evidence' | 'answered' | 'refused' | 'comparing';
const unavailable: Record<State, string[]> = {
  empty: ['reach', 'compare', 'cancel', 'back'],
  area: ['compare', 'cancel'],
  evidence: ['compare', 'cancel'],
  answered: ['cancel'],
  refused: ['reach', 'compare', 'cancel'],
  comparing: ['compare'],
};
const actions = [
  'press',
  'find',
  'reach',
  'compare',
  'cancel',
  'back',
  'reset',
  'language',
  'release',
] as const;
const pairs = (Object.keys(unavailable) as State[]).flatMap((state) =>
  actions
    .filter((action) => !unavailable[state].includes(action))
    .flatMap((action) =>
      ['oldest', 'newest'].map((order) => ({ state, action, order })),
    ),
);

it.each(pairs)(
  '$state then $action, $order reply first',
  async ({ state, action, order }) => {
    const service = placeService({
      manual: true,
      sea: state === 'refused' ? [SPOT] : [],
    });
    const { root } = await mountPage({ service });
    const click = (selector: string) => press(root.querySelector(selector));
    const spot = (point: typeof SPOT) =>
      pressGround(point.longitude * FRAME, point.latitude * FRAME);
    const reach = () => click('[data-reach="walk-a"]');
    async function compare() {
      await spot(SECOND_SPOT);
      await click('[data-action="second-compare"]');
    }
    async function reply() {
      service.letGo(order === 'oldest' ? 0 : service.waiting - 1);
      await flush();
    }
    if (state !== 'empty') {
      await pressGround(MIDDLE, MIDDLE);
      if (state !== 'area') await reply();
      if (state === 'answered' || state === 'comparing') await reply();
      if (state === 'comparing') await compare();
    }
    const ready = state === 'answered' || state === 'comparing';
    expect(getArea().choice?.phase).toBe(
      state === 'empty'
        ? undefined
        : state === 'area'
          ? 'pending'
          : state === 'refused'
            ? 'outside'
            : 'accepted',
    );
    expect(!!getArea().choice?.answer).toBe(ready);
    expect(service.waiting).toBe(
      Number(['area', 'evidence', 'comparing'].includes(state)),
    );
    const count = service.posted.length;
    switch (action) {
      case 'press':
        await spot(THIRD_SPOT);
        break;
      case 'find':
        await findCentre(root);
        break;
      case 'reach':
        await reach();
        if (state === 'comparing') {
          const statuses = root.querySelectorAll(
            '[data-part="place-card"] [role="status"]',
          );
          expect(
            [...statuses].filter(
              (node) => node.textContent === text('en', 'pick.reading'),
            ),
          ).toHaveLength(1);
          expect(
            root.querySelector('[data-action="second-cancel"]'),
          ).not.toBeNull();
        }
        break;
      case 'compare':
        await compare();
        break;
      case 'cancel':
        await click('[data-action="second-cancel"]');
        break;
      case 'back':
        await click('[data-action="place-back"]');
        break;
      case 'reset':
        await click('[data-control="reset"]');
        break;
      case 'language':
        await click('[data-control="language"]');
        break;
      case 'release':
        service.state.release = 'rel_other';
        if (state === 'answered') await reach();
        else if (!service.waiting) await spot(SECOND_SPOT);
    }
    while (service.waiting) await reply();
    checkPair(root, state, action, service.posted.length - count);
  },
);

function checkPair(
  root: HTMLElement,
  state: State,
  action: (typeof actions)[number],
  posted: number,
) {
  const { choice, second } = getArea();
  const ready = state === 'answered' || state === 'comparing';
  expect(status(root)).not.toBe(
    text(action === 'language' ? 'ar' : 'en', 'pick.reading'),
  );
  expectCentre(root, action === 'find');
  expect(!!getArea().releaseChanged).toBe(action === 'release');
  if (action === 'language')
    expect(root.querySelector('.shell')?.getAttribute('lang')).toBe('ar');
  if (
    state === 'comparing' &&
    ['cancel', 'back', 'reset', 'find', 'press'].includes(action)
  )
    expect(posted).toBe(0);
  if (
    ['find', 'reset', 'release'].includes(action) ||
    (action === 'back' && state !== 'comparing') ||
    (state === 'empty' && action === 'language')
  ) {
    expect(card(root)).toBeNull();
    expect(choice).toBeUndefined();
    expect(second).toBeFalsy();
    return;
  }
  const refused = state === 'refused' && action === 'language';
  expect(choice?.phase).toBe(refused ? 'outside' : 'accepted');
  expect(choice?.answer?.read.kind).toBe(refused ? undefined : 'held');
  expect(choice?.presetId).toBe(action === 'reach' ? 'walk-a' : 'distance-b');
  expect(choice?.origin).toEqual({
    kind: 'pin',
    pin: action === 'press' && !ready ? THIRD_SPOT : SPOT,
  });
  const compared =
    action === 'compare' ||
    (state === 'comparing' && ['reach', 'language'].includes(action));
  const offered = ready && action === 'press';
  expect(second?.phase).toBe(
    compared ? 'compared' : offered ? 'offered' : undefined,
  );
  expect(second?.answer?.read.kind).toBe(compared ? 'held' : undefined);
  expect(second?.origin).toEqual(
    compared || offered
      ? { kind: 'pin', pin: offered ? THIRD_SPOT : SECOND_SPOT }
      : undefined,
  );
  expect(root.querySelectorAll('[data-part="place-compare"]')).toHaveLength(
    compared ? 1 : 0,
  );
}

it.each(LANGUAGES)(
  'the opening overlay follows the map frame direction in %s',
  async (language) => {
    const { root } = await mountPage({ language });
    const frame = root.querySelector<HTMLElement>('.map-frame');
    const overlay = root.querySelector<HTMLElement>(
      '[data-part="area-overlay"]',
    );
    expect(frame?.dir).toBe(language === 'ar' ? 'rtl' : 'ltr');
    expect(overlay?.dir).toBe(frame?.dir);
    expect(frame?.querySelector<HTMLElement>('.stage-host')?.dir).toBe('ltr');
  },
);
