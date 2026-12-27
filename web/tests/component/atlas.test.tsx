// @vitest-environment jsdom
import {
  cleanup,
  fireEvent,
  render,
  act,
  waitFor,
} from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { readUseChoice, resetUseChoice } from '../../src/stage/layers/land-use';
import { importsPacket, licencesPacket } from '../support/market';
import { MountedPublicShell } from '../../src/app/MountedPublicShell';

afterEach(() => {
  cleanup();
  resetUseChoice();
  vi.unstubAllGlobals();
  history.replaceState(null, '', '/');
});

const unavailable = () =>
  vi.fn<typeof globalThis.fetch>(
    async () => new Response(null, { status: 404 }),
  );
async function atlas(transport = unavailable()) {
  vi.stubGlobal('fetch', transport);
  const { container } = render(<MountedPublicShell extractUrl={null} />);
  await act(async () => {});
  return (selector: string) => container.querySelector<HTMLElement>(selector);
}

it('opens the site journey from Explore without picking a place or a size', async () => {
  const get = await atlas();
  expect(get('.atlas-brand')?.textContent ?? '').toContain('Qatar Atlas');
  fireEvent.click(get('[data-topics]')!);
  expect(get('[data-atlas-site]')).not.toBeNull();
  fireEvent.click(get('[data-atlas-site]')!);
  expect(document.activeElement).toBe(get('[data-picker="place"] input'));
  expect(get('[data-part="place-selected"]')).toBeNull();
  expect(get('[data-part="outline"]')).toBeNull();
});
it('keeps Explore and the draft on the language switch and returns to its trigger', async () => {
  const get = await atlas();
  fireEvent.change(get('input')!, { target: { value: 'INVENTED' } });
  fireEvent.click(get('[data-topics]')!);
  fireEvent.click(get('[data-control="language"]')!);
  expect(get('.atlas-brand')?.textContent ?? '').toContain('أطلس قطر');
  expect(get('[data-atlas-site]')?.textContent).toBe('اختيار الموقع');
  fireEvent.keyDown(document, { key: 'Escape' });
  expect(document.activeElement).toBe(get('[data-topics]'));
  expect(get('input')).toHaveProperty('value', 'INVENTED');
});

it('offers shop, hotel and factory first and never prints origin labels', async () => {
  const get = await atlas();
  fireEvent.click(get('[data-topics]')!);
  expect(get('.opening-topics')?.textContent).not.toMatch(/\bpublic\b/i);
  expect(
    [...document.querySelectorAll('[data-group]')]
      .slice(0, 3)
      .map((el) => el.getAttribute('data-group')),
  ).toEqual(['opening.shop', 'opening.hotels', 'opening.factory']);
});

it('keeps a missed question editable and offers working starts with no guessed match', async () => {
  const get = await atlas();
  const input = get('input')!;
  fireEvent.change(input, { target: { value: 'SYN-Orchid?' } });
  fireEvent.submit(input.closest('form')!);
  expect(get('[data-choice]')).toBeNull();
  expect(get('input')).toHaveProperty('value', 'SYN-Orchid?');
  expect(get('[data-recover="land_prices"]')?.textContent).toBe(
    'I need a site for my shop. What are land prices by district?',
  );
  fireEvent.click(get('[data-recover="land_prices"]')!);
  expect(readUseChoice()).toEqual({ kind: 'chosen', key: 'CommercialPrices' });
  expect(get('[data-scene="area"]')).not.toBeNull();
});

it.each([
  ['shop', 'land_prices', 'sale_prices'],
  ['hotels', 'planned_rail', 'hotel_season'],
  ['factory', 'electricity_growth', 'building_permits'],
])(
  'keeps the %s topic beside the map through a second question and Back',
  async (topic, first, next) => {
    const get = await atlas();
    fireEvent.click(get('[data-topics]')!);
    fireEvent.click(
      get('[data-group="opening.' + topic + '"] [data-topic="' + first + '"]')!,
    );
    expect(
      get('[data-part="reading-line"] [data-kind="subject"]')?.textContent,
    ).toBeTruthy();
    const note = get('[data-check]')!;
    expect(note.dataset.check).toBe('atlas.check.' + topic);
    expect(get('[data-next="' + next + '"]')?.textContent).toBeTruthy();
    fireEvent.click(get('[data-next="' + next + '"]')!);
    expect(get('[data-part="answer-page"]')?.dataset.question).toBe(next);
    fireEvent.click(get('[data-action="answer-back"]')!);
    expect(get('[data-part="answer-page"]')?.dataset.question).toBe(first);
    expect(get('[data-check]')?.dataset.check).toBe('atlas.check.' + topic);
    fireEvent.click(get('[data-action="answer-back"]')!);
    expect(get('[data-scene="opening"]')).not.toBeNull();
  },
);

function type(node: HTMLElement, words: string) {
  fireEvent.change(node, { target: { value: words } });
  fireEvent.submit(node.closest('form')!);
}

it('retains an accepted place across typed offers and restores its period on Back', async () => {
  const get = await atlas();
  type(get('.public-opening input')!, 'health centres in Doha?');
  expect(get('[data-offer-context]')?.textContent?.toLowerCase()).toContain(
    'doha',
  );
  expect(get('[data-choice="health_centres"]')).not.toBeNull();
  fireEvent.click(get('[data-choice="health_centres"]')!);
  const place = get('[data-kind="municipality"]')?.dataset.value;
  expect(place).toBe('doha');
  type(get('[data-follow] input')!, 'planned rail in the evening?');
  expect(get('[data-part="answer-page"]')?.dataset.question).toBe(
    'health_centres',
  );
  fireEvent.click(get('[data-follow] [data-choice="planned_rail"]')!);
  expect(get('[data-kind="municipality"]')?.dataset.value).toBe(place);
  expect(get('[data-kind="when"]')?.dataset.value).toBe('evening');
  fireEvent.click(get('[data-kind="municipality"] [data-action="remove"]')!);
  expect(get('[data-kind="municipality"]')).toBeNull();
  expect(get('[data-kind="when"]')?.dataset.value).toBe('evening');
  fireEvent.click(get('[data-action="answer-back"]')!);
  expect(get('[data-kind="municipality"]')?.dataset.value).toBe(place);
  expect(get('[data-kind="when"]')?.dataset.value).toBe('evening');
  fireEvent.click(get('[data-action="answer-back"]')!);
  expect(get('[data-kind="when"]')).toBeNull();
  expect(get('[data-kind="municipality"]')?.dataset.value).toBe(place);
  fireEvent.click(get('[data-control="reset"]')!);
  expect(get('.public-opening input')).toHaveProperty('value', '');
});

it('gives people by hour an explicit period preview and a related map', async () => {
  const get = await atlas();
  fireEvent.click(get('[data-topics]')!);
  fireEvent.click(get('[data-topic="people_by_hour"]')!);
  expect(get('[data-preview=hours]')).not.toBeNull();
  expect(get('[data-preview] [data-fact-chip]')).toBeNull();
  fireEvent.click(get('[data-plan="friday"]')!);
  expect(get('[data-plan="friday"]')?.getAttribute('aria-pressed')).toBe(
    'true',
  );
  expect(get('[data-sentence] [data-choice="places_nearby"]')).not.toBeNull();
});
it('chooses commercial prices for the shop, then forgets the use on Start over', async () => {
  const get = await atlas();
  fireEvent.click(get('[data-question="land_prices"]')!);
  expect(readUseChoice()).toEqual({ kind: 'chosen', key: 'CommercialPrices' });
  fireEvent.click(get('[data-control="reset"]')!);
  expect(readUseChoice()).toEqual({ kind: 'initial' });
});

it('opens hotel months and then planned transport, leaving project announcements to suppliers', async () => {
  const get = await atlas();
  const button = get('[data-question="hotel_season"]');
  expect(button?.textContent).toBe(
    'I’m planning a hotel. How does hotel demand vary by month?',
  );
  fireEvent.click(button!);
  expect(get('[data-part=answer-page]')?.dataset.question).toBe('hotel_season');
  expect(get('[data-next=land_prices]')).toBeNull();
  expect(get('[data-next=places_nearby]')).not.toBeNull();
  fireEvent.click(get('[data-next=planned_rail]')!);
  expect(get('[data-check]')?.dataset.check).toBe('atlas.check.hotels');
  expect(get('.layer-chooser select')).toHaveProperty('value', 'rail_plan');
});
it('does not display a residential or commercial price as industrial land', async () => {
  const get = await atlas();
  fireEvent.click(get('[data-topics]')!);
  fireEvent.click(
    get('[data-group="opening.factory"] [data-topic="land_prices"]')!,
  );
  expect(get('[data-industrial-gap]')?.textContent).toBe(
    'The guide has no prices for industrial land. Plot uses and building limits can be checked separately.',
  );
  expect(get('.layer-chooser')).toBeNull();
  expect(get('[data-next="electricity_growth"]')).not.toBeNull();
  fireEvent.click(get('[data-next="electricity_growth"]')!);
  expect(get('[data-next="land_prices"]')).toBeNull();
  expect(get('[data-next="foreign_projects"]')).not.toBeNull();
});

it('starts a confirmed question from the site tools, remembers its chosen place through the list and Back', async () => {
  const listed = await import('../../src/journeys/ListedCandidates');
  const lookup = vi
    .spyOn(listed, 'findListed')
    .mockImplementation(async (query) => ({
      candidates: [
        {
          key: 'district:INVENTED-' + query,
          kind: 'place',
          label_en: 'INVENTED-' + query,
          label_ar: 'ساحة مخترعة',
          source_id: 'SYN-garden',
          source: 'gazetteer',
          match: 'exact',
          within: null,
          place_kind: 'district',
        },
      ],
      sources: [],
    }));
  const get = await atlas();
  const pick = async (words: string) => {
    fireEvent.change(get('.resolve-picker input')!, {
      target: { value: words },
    });
    await act(async () => {
      fireEvent.submit(get('.resolve-picker')!);
    });
    fireEvent.click(get('[data-candidate]')!);
  };
  try {
    fireEvent.click(get('[data-topics]')!);
    fireEvent.click(get('[data-atlas-site]')!);
    await pick('Court');
    expect(get('[data-part=place-selected]')?.textContent).toContain(
      'INVENTED-Court',
    );
    expect(get('[data-follow] input')).not.toBeNull();
    fireEvent.change(get('[data-follow] input')!, {
      target: { value: 'planned rail?' },
    });
    fireEvent.submit(get('[data-follow] form')!);
    expect(get('[data-part=answer-page]')).toBeNull();
    fireEvent.click(get('[data-choice=planned_rail]')!);
    expect(get('[data-part=answer-page]')?.dataset.question).toBe(
      'planned_rail',
    );
    fireEvent.click(get('[data-control=gazetteer]')!);
    await pick('Park');
    expect(get('[data-part=place-selected]')?.textContent).toContain(
      'INVENTED-Park',
    );
    fireEvent.click(get('[data-action=answer-back]')!);
    expect(get('[data-part=place-selected]')?.textContent).toContain(
      'INVENTED-Court',
    );
    fireEvent.click(get('[data-control=reset]')!);
    expect(get('[data-part=place-selected]')).toBeNull();
  } finally {
    lookup.mockRestore();
  }
});

it('asks for a licence trade before requesting figures and keeps the chosen one on the reading line', async () => {
  const get = await atlas();
  fireEvent.click(get('[data-topics]')!);
  fireEvent.click(get('[data-topic=licences]')!);
  expect(
    [...document.querySelectorAll<HTMLElement>('[data-trade]')].map(
      (n) => n.dataset.trade,
    ),
  ).toEqual(['cafe', 'restaurant', 'food_shop', 'medical']);
  expect(get('[data-market-state]')).toBeNull();
  fireEvent.click(get('[data-trade=cafe]')!);
  expect(get('[data-kind=business]')?.dataset.value).toBe('cafe');
  expect(get('[data-trade]')).toBeNull();
  fireEvent.click(get('[data-action=answer-back]')!);
  expect(get('[data-trade]')).not.toBeNull();
});

it('keeps a confirmed food shop question and offers a place and district comparison on the same turn', async () => {
  const transport = unavailable();
  const get = await atlas(transport);
  fireEvent.change(get('.public-opening input')!, {
    target: { value: 'Which grocery shops are near West Bay?' },
  });
  fireEvent.submit(get('.public-opening form')!);
  expect(get('[data-choice=places_nearby]')).not.toBeNull();
  expect(get('[data-offer-context=place]')?.textContent).toBe('West Bay');
  fireEvent.click(get('[data-choice=places_nearby]')!);
  expect(get('[data-kind=business]')?.dataset.value).toBe('food_shop');
  expect(get('[data-need=area] [data-picker=place] input')).not.toBeNull();
  expect(get('[data-need=area] [data-picker=place] input')).toHaveProperty(
    'value',
    'West Bay',
  );
  expect(
    get('[data-need=area] [data-picker=place] [role=status]')?.textContent,
  ).toBe('Searching the place list…');
  expect(get('[data-place-preset]')).toBeNull();
  await act(async () => {});
  expect(
    transport.mock.calls
      .filter(([url]) => String(url).includes('/api/tools/resolve'))
      .map(([, options]) => JSON.parse(String(options?.body)).text),
  ).toEqual(['West Bay']);
  fireEvent.click(get('[data-compare-districts]')!);
  expect(get('[data-need=districts] input')).not.toBeNull();
  fireEvent.click(get('[data-action=answer-back]')!);
  expect(get('[data-kind=business]')?.dataset.value).toBe('food_shop');
});
it('repeats the factory question at the head of its answer', async () => {
  const get = await atlas();
  fireEvent.click(get('[data-question=electricity_growth]')!);
  expect(get('[data-part=answer-title]')?.textContent).toBe(
    'Where has electricity use grown across Qatar?',
  );
});
it('announces a place lookup and gives three working plans when nothing matches', async () => {
  const get = await atlas();
  fireEvent.change(get('.public-opening input')!, {
    target: { value: 'SYN-Orchid' },
  });
  fireEvent.submit(get('.public-opening form')!);
  expect(get('.public-opening [data-searching]')?.textContent).toBe(
    'Searching the place list…',
  );
  await act(async () => {});
  expect(get('.public-opening [data-searching]')).toBeNull();
  expect(
    document.querySelectorAll('.public-opening button[data-question]'),
  ).toHaveLength(3);
});
it('opens the optional site controls separately from the map answer', async () => {
  const get = await atlas();
  fireEvent.click(get('[data-question=electricity_growth]')!);
  const details = get(
    '.public-story details.story-selection',
  ) as HTMLDetailsElement;
  expect(details.open).toBe(false);
  expect(details.querySelector('summary')?.textContent).toBe(
    'Choose a site on the map or by name',
  );
  fireEvent.click(details.querySelector('summary')!);
  expect(details.open).toBe(true);
  expect(get('.public-story [data-picker=place] input')).not.toBeNull();
});
it('offers district totals beside the municipal age limitation without treating them as ages', async () => {
  const get = await atlas();
  fireEvent.click(get('[data-topics]')!);
  fireEvent.click(get('[data-topic=residents_by_age]')!);
  expect(get('[data-compare=residents]')?.textContent).toBe(
    'Compare district populations',
  );
  fireEvent.click(get('[data-compare=residents]')!);
  expect(get('[data-need=districts] input')).not.toBeNull();
  expect(get('[data-part=answer-page]')?.dataset.question).toBe(
    'districts_residents',
  );
});
it('compares district hotel listings separately from the national months', async () => {
  const get = await atlas();
  fireEvent.click(get('[data-question=hotel_season]')!);
  expect(get('[data-compare=hotels]')?.textContent).toBe(
    'Compare hotel listings by district',
  );
  fireEvent.click(get('[data-compare=hotels]')!);
  expect(get('[data-kind=business]')?.dataset.value).toBe('hotel');
  expect(get('[data-part=answer-page]')?.dataset.question).toBe(
    'districts_listed',
  );
  expect(get('[data-need=districts] input')).not.toBeNull();
  fireEvent.click(get('[data-action=answer-back]')!);
  expect(get('[data-part=answer-page]')?.dataset.question).toBe('hotel_season');
});

it.each(['en', 'ar'] as const)(
  'keeps Display, language and Start over in the same header after an example (%s)',
  async (lang) => {
    const get = await atlas();
    if (lang === 'ar') fireEvent.click(get('[data-control=language]')!);
    const labels = () =>
      [
        ...document.querySelectorAll(
          '.topbar .display-toggle,.topbar [data-control=reset],.topbar [data-control=language]',
        ),
      ].map((n) => n.textContent);
    const opening = labels();
    fireEvent.click(get('[data-question=electricity_growth]')!);
    expect(labels()).toEqual(opening);
    expect(get('.display-options [data-part=ask-bar]')).not.toBeNull();
    const toggle = get('.display-toggle')!;
    fireEvent.click(toggle);
    expect(toggle.getAttribute('aria-expanded')).toBe('true');
    fireEvent.keyDown(get('[data-control=motion]')!, { key: 'Escape' });
    expect(toggle.getAttribute('aria-expanded')).toBe('false');
    expect(document.activeElement).toBe(toggle);
  },
);

for (const language of ['en', 'ar'] as const) {
  it.each(['topics', 'typed'])(
    `T1 opens medical licences from %s in ${language}`,
    async (from) => {
      const get = await atlas();
      if (language === 'ar') fireEvent.click(get('[data-control=language]')!);
      importsPacket().mount();
      if (from === 'typed') {
        type(
          get('.public-opening input')!,
          language === 'en' ? 'import' : 'من أين تستورد قطر',
        );
        fireEvent.click(get('[data-choice=imports_by_origin]')!);
      } else {
        fireEvent.click(get('[data-topics]')!);
        fireEvent.click(
          get('[data-group="opening.market"] [data-topic=imports_by_origin]')!,
        );
      }
      await waitFor(() => expect(get('.market-next')).not.toBeNull());
      licencesPacket().mount();
      fireEvent.click(get('.market-next')!);
      expect(get('[data-part=answer-page]')?.dataset.question).toBe('licences');
      expect(get('[data-kind=business]')?.dataset.value).toBe('medical');
      expect(get('[data-trade]')).toBeNull();
      expect(get('[data-check]')?.dataset.check).toBe('atlas.check.market');
      expect(get('[data-next=foreign_projects]')).not.toBeNull();
      await waitFor(() =>
        expect(document.querySelectorAll('.market-column table')).toHaveLength(
          2,
        ),
      );
    },
  );

  it(`T2 compares populations from a clinic in ${language}`, async () => {
    const get = await atlas();
    if (language === 'ar') fireEvent.click(get('[data-control=language]')!);
    fireEvent.click(get('[data-topics]')!);
    fireEvent.click(
      get('[data-group="opening.healthcare"] [data-topic=health_centres]')!,
    );
    expect(get('[data-compare=residents]')).not.toBeNull();
    fireEvent.click(get('[data-compare=residents]')!);
    expect(get('[data-need=districts] input')).not.toBeNull();
    expect(get('[data-part=answer-page]')?.dataset.question).toBe(
      'districts_residents',
    );
  });
}

it.each([
  'compare districts',
  'two districts',
  'مقارنة حيّين',
  'مقارنة الأحياء',
])('T2 opens the district picker for %s', async (words) => {
  const get = await atlas();
  if (words.startsWith('م')) fireEvent.click(get('[data-control=language]')!);
  type(get('.public-opening input')!, words);
  const offered = get('[data-choice=districts_residents]');
  expect(offered).not.toBeNull();
  fireEvent.click(offered!);
  expect(get('[data-need=districts] input')).not.toBeNull();
  expect(get('[data-part=answer-page]')?.dataset.question).toBe(
    'districts_residents',
  );
});
