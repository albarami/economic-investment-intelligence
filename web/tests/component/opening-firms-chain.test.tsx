// @vitest-environment jsdom
/**
 * S3-T10: the opening screen reads an invented, successful firms-per-tower
 * chain through its existing API client (`loadPublicLayer`, then
 * `loadRegistryInput`), offline, in English and Arabic. Each plant changes one
 * input of the fixture and asserts its own refusal reason.
 */
import {
  act,
  cleanup,
  fireEvent,
  render,
  waitFor,
} from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { loadPublicLayer } from '../../src/api/public-layer';
import { MountedPublicShell } from '../../src/app/MountedPublicShell';
import { text } from '../../src/i18n';
import { resetArea, releaseAreaClient } from '../../src/state/area-actions';
import { FC_ALEPH, FC_GIMEL, fcPayload } from '../fixtures/fc-firms';
import { numeralsOutsideChips } from '../fixtures/numerals';
import {
  chainFetch,
  firmsChain,
  type FirmsChain,
} from '../fixtures/opening-firms-chain';

afterEach(() => {
  cleanup();
  resetArea();
  releaseAreaClient();
  vi.unstubAllGlobals();
  history.replaceState(null, '', '/');
});

const LANGUAGES = ['en', 'ar'] as const;
type Json = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any
const payload = (chain: FirmsChain) => chain.layer.payload as Json;

/** The opening screen, its guided-story action, then the firms layer. */
async function openFirms(chain: FirmsChain, language: 'en' | 'ar') {
  history.replaceState(null, '', '/?lang=' + language);
  const seen: string[] = [];
  vi.stubGlobal('fetch', chainFetch(chain, seen));
  const view = render(<MountedPublicShell extractUrl={null} />);
  await act(async () => undefined);
  expect(view.container.querySelector('[data-scene="opening"]')).not.toBeNull();
  fireEvent.click(
    view.container.querySelector('[data-action="guided-story"]')!,
  );
  await act(async () =>
    fireEvent.change(view.container.querySelector('.layer-chooser select')!, {
      target: { value: 'fc_firms_per_tower' },
    }),
  );
  await waitFor(() =>
    expect(
      view.container.querySelector(
        '[data-part="public-layers"], [role="alert"]',
      ),
    ).not.toBeNull(),
  );
  return { view, seen };
}

for (const language of LANGUAGES)
  it(`reads the successful firms chain on the opening screen (${language})`, async () => {
    const chain = firmsChain();
    const { view, seen } = await openFirms(chain, language);
    expect(document.documentElement.lang).toBe(language);
    expect(view.queryByRole('alert')).toBeNull();
    expect(
      view.container.querySelector('[data-part="layer-refusal"]'),
    ).toBeNull();
    // Each fact resolved through its own lineage route; nothing left the origin.
    for (const fact of chain.layer.facts)
      expect(seen).toContain('/api/facts/' + fact.fact_id + '/lineage');
    expect(seen.every((path) => path.startsWith('/api/'))).toBe(true);
    const legend = view.container.querySelector(
      '[data-part="fc-firms-legend"]',
    );
    expect(
      [...(legend?.querySelectorAll('[data-fact-chip]') ?? [])].map((chip) =>
        chip.getAttribute('data-state'),
      ),
    ).toEqual(['ready', 'ready', 'ready', 'ready', 'ready']);
    expect(legend?.querySelector('[data-legend="name"]')?.textContent).toBe(
      text(language, 'layers.name.fc_firms_per_tower'),
    );
    fireEvent.click(view.getByRole('button', { name: 'Invented Tower Aleph' }));
    const panel = view.container.querySelector(
      '[data-part="fc-firms-tower-panel"]',
    );
    const count = panel?.querySelector(`[data-fact-id="${FC_ALEPH}"]`);
    expect(count?.getAttribute('data-fact-chip')).toBe('value');
    expect(count?.querySelector('.chip-num')?.textContent).toBe('4');
    expect(
      view.getByRole('button', { name: 'Invented House Aleph' }),
    ).toBeTruthy();
    expect(numeralsOutsideChips(view.container)).toEqual([]);
  });

for (const language of LANGUAGES)
  it(`draws the firms route with its three missing credit fields named (${language})`, async () => {
    const chain = firmsChain();
    payload(chain).sources = fcPayload().sources;
    const { view } = await openFirms(chain, language);
    expect(
      view.container.querySelector('[data-part="layer-refusal"]'),
    ).toBeNull();
    expect(
      view.getByRole('button', { name: 'Invented Tower Aleph' }),
    ).toBeTruthy();
    const credit = view.container.querySelector(
      '[data-part="layer-chain"] [data-component="source_credit"]',
    )!;
    expect(
      [...credit.querySelectorAll('[data-missing]')].map((entry) =>
        entry.getAttribute('data-missing'),
      ),
    ).toEqual(['licence_basis', 'terms_words', 'terms_read_on']);
  });

/** Plant 1: one chain link is missing. Each changes one input only. */
const MISSING_LINK: Record<string, (chain: FirmsChain) => void> = {
  'the lineage of one fact': (chain) => {
    delete chain.lineages[FC_GIMEL];
  },
  'the table in the release': (chain) => {
    chain.release.tables = [];
  },
  // Every fact shares one lineage, so the source row is removed from the chain.
  'the source of the lineage': (chain) => {
    for (const row of Object.values(chain.lineages)) row!.sources = [];
  },
};

for (const [link, plant] of Object.entries(MISSING_LINK)) {
  it(`a chain missing ${link} is refused by the client with chain_refused`, async () => {
    const chain = firmsChain();
    plant(chain);
    vi.stubGlobal('fetch', chainFetch(chain));
    await expect(loadPublicLayer('fc_firms_per_tower')).rejects.toThrow(
      /^chain_refused$/,
    );
  });
  for (const language of LANGUAGES)
    it(`a chain missing ${link} shows the unavailable alert and no firm (${language})`, async () => {
      const chain = firmsChain();
      plant(chain);
      const { view } = await openFirms(chain, language);
      expect(view.getByRole('alert').textContent).toBe(
        text(language, 'layers.unavailable'),
      );
      expect(
        view.container.querySelector('[data-part="fc-firms-legend"]'),
      ).toBeNull();
      expect(
        view.queryByRole('button', { name: 'Invented Tower Aleph' }),
      ).toBeNull();
    });
}

/** Plants 2 and 3: a value outside its closed type, and a numeral outside a chip. */
const REFUSED: Record<string, [string, (chain: FirmsChain) => void]> = {
  'a tower class outside the closed bands': [
    'night_class_missing',
    (chain) => {
      payload(chain).layers[0].features[0].class_id = 'band_extreme';
    },
  ],
  'a direction outside the closed directions': [
    'legend_count_unbound',
    (chain) => {
      payload(chain).fc_firms.direction = 'sideways';
    },
  ],
  'a numeral in a company field': [
    'numeral_in_plain_segment',
    (chain) => {
      payload(chain).fc_firms.companies[0].fields[0].text = 'Invented House 7';
    },
  ],
  'a numeral in a tower name': [
    'numeral_in_plain_segment',
    (chain) => {
      payload(chain).layers[0].features[0].words.name = 'Invented Tower 12';
    },
  ],
};

for (const [name, [reason, plant]] of Object.entries(REFUSED))
  for (const language of LANGUAGES)
    it(`${name} is refused with ${reason} (${language})`, async () => {
      const chain = firmsChain();
      plant(chain);
      const { view } = await openFirms(chain, language);
      expect(
        view.container
          .querySelector('[data-part="layer-refusal"]')
          ?.getAttribute('data-refusal'),
      ).toBe(reason);
      expect(
        view.container.querySelector('[data-part="fc-firms-legend"]'),
      ).toBeNull();
      expect(numeralsOutsideChips(view.container)).toEqual([]);
    });

/** Every decimal digit script, at each position and fused or split, is refused. */
const DIGITS = ['7', '٧', '۷', '७', '７', '๗'];
const PLACES = [
  (d: string) => d + ' Invented House',
  (d: string) => 'Invented ' + d + ' House',
  (d: string) => 'Invented House ' + d,
  (d: string) => 'Invented House' + d,
  (d: string) => d,
];
it('a numeral of any script and place in a company field is refused', async () => {
  for (const digit of DIGITS)
    for (const place of PLACES) {
      const chain = firmsChain();
      payload(chain).fc_firms.companies[0].fields[0].text = place(digit);
      const { view } = await openFirms(chain, 'en');
      expect(
        view.container
          .querySelector('[data-part="layer-refusal"]')
          ?.getAttribute('data-refusal'),
        place(digit),
      ).toBe('numeral_in_plain_segment');
      expect(numeralsOutsideChips(view.container)).toEqual([]);
      cleanup();
    }
});
