// @vitest-environment jsdom
import { readFileSync } from 'node:fs';
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import * as layers from '../../src/api/public-layer';
import { businessPath } from '../../src/atlas/business-path';
import { AddressSearch } from '../../src/controls/AddressSearch';
import { text } from '../../src/i18n';
import * as list from '../../src/journeys/ListedCandidates';
import { SitePicker } from '../../src/journeys/PublicStory';
import {
  choosePlace,
  registerFetch,
  registerPort,
  releaseAreaClient,
  releasePort,
  resetArea,
} from '../../src/state/area-actions';
import { getArea } from '../../src/state/store';
import { plainPort } from '../fixtures/plain-port';
import { partOf, Rows } from '../../src/journeys/press/slots';
import {
  placeService,
  spotAnswer,
  SPOT,
  SECOND_SPOT,
} from '../fixtures/pressed-place';
import responses from '../fixtures/public-layer-responses.json';
import { routeRegistry, routeInput } from '../fixtures/public-route-registry';
import { mountedStage } from '../unit/drawn-stage';

let token = 0;
afterEach(() => {
  cleanup();
  releasePort(token);
  resetArea();
  releaseAreaClient();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});
const css = (path: string) => readFileSync('src/' + path + '.css', 'utf8');
const candidate = {
  kind: 'place',
  source: 'gazetteer',
  key: 'INVENTED-landmark-a',
  place_kind: 'landmark',
  source_id: 'src-invented',
  match: 'exact',
  label_ar: 'معلم تجريبي',
  label_en: 'Invented landmark',
  within: null,
} as const;

for (const language of ['en', 'ar'] as const) {
  it.each(['mouse', 'keyboard'])(
    'T9a moves to the exact published key before a size and restores the camera with %s in ' +
      language,
    async (mode) => {
      const restore = vi.fn(),
        preview = vi.fn(() => restore);
      token = registerPort({ ...plainPort(400, 300), preview });
      const body = responses.landmarks as unknown as Parameters<
        typeof routeRegistry
      >[0];
      vi.spyOn(layers, 'loadPublicLayer').mockReturnValue(
        Object.assign(
          Promise.resolve({
            registry: routeRegistry(body),
            input: routeInput(body),
            payload: body.payload,
            status: 'ok' as const,
          }),
          { abort: vi.fn() },
        ),
      );
      vi.spyOn(list, 'findListed').mockResolvedValue({
        candidates: [candidate],
        sources: [],
      });
      const view = render(<SitePicker language={language} />);
      fireEvent.change(view.container.querySelector('input')!, {
        target: { value: candidate.label_en },
      });
      await act(async () => {
        fireEvent.submit(view.container.querySelector('form')!);
      });
      const button =
        view.container.querySelector<HTMLButtonElement>('[data-candidate]')!;
      await act(async () => {
        if (mode === 'keyboard') {
          button.focus();
          fireEvent.keyDown(button, { key: 'Enter' });
          button.click();
        } else fireEvent.click(button, { detail: 1 });
      });
      expect(preview).toHaveBeenCalledExactlyOnceWith({
        longitude: 1,
        latitude: 1,
      });
      expect(getArea().presented).toBeNull();
      view.unmount();
      expect(restore).toHaveBeenCalledOnce();
      const unmatched = render(
        <SitePicker
          language={language}
          named={{ ...candidate, key: 'INVENTED-unlisted-point' }}
        />,
      );
      await act(async () => {});
      expect(preview).toHaveBeenCalledOnce();
      expect(
        unmatched.container.querySelector('[role="status"]')?.textContent,
      ).toBe(text(language, 'market.sheet.zoomGap'));
    },
  );
  it(
    'T9bcf names the place, explains the circle and groups the sizes without repeated tags in ' +
      language,
    () => {
      const { container } = render(
        <SitePicker language={language} named={candidate} />,
      );
      expect(
        container.querySelector('[data-reach-note]')?.textContent ?? '',
      ).toMatch(language === 'en' ? /circle.*water/i : /الدائرة.*الماء/);
      expect(container.querySelectorAll('[data-place-preset]')).toHaveLength(9);
      expect(
        container.querySelectorAll('[data-place-preset] .chip-tag'),
      ).toHaveLength(0);
      expect(
        container.querySelector('[data-part="place-selected"]')?.textContent,
      ).toContain(candidate[('label_' + language) as 'label_ar' | 'label_en']);
      expect(css('atlas/places')).toMatch(/place-selected[^}]*font-size:/);
      expect(css('atlas/places')).toMatch(
        /\.place-card h1[^}]+published_text[^}]+font: inherit/,
      );
    },
  );
  it(
    'T9de speaks of what is measured and offers licence changes for a shop in ' +
      language,
    () => {
      const result = businessPath({
        key: 'licences',
        values: { business: 'shop', municipality: 'doha' },
      });
      expect(result.next).toContain('licences_issued_cancelled');
      expect(text(language, result.check)).toMatch(
        language === 'en' ? /licences/i : /الرخص/,
      );
      expect(text(language, 'layers.not_ranked.missing_input')).not.toMatch(
        /series|سلسلة/,
      );
    },
  );
  it(
    'T9h keeps both ends of a mixed-script search clear in ' + language,
    () => {
      const view = render(
        <div dir={language === 'ar' ? 'rtl' : 'ltr'}>
          <AddressSearch language={language} local={() => null}>
            <span />
          </AddressSearch>
        </div>,
      );
      const input = view.getByRole('searchbox');
      fireEvent.change(input, {
        target: { value: language === 'en' ? 'أين' : 'Where' },
      });
      expect(input.getAttribute('dir')).toBe('auto');
      expect(css('styles/opening')).toMatch(
        /input:dir\(rtl\)[^{]*\{[^}]*padding-inline-start:/,
      );
      expect(css('styles/opening')).toMatch(
        /input:dir\(ltr\)[^{]*\{[^}]*padding-inline-start:/,
      );
    },
  );
  it(
    'T9ln labels every upper bound, including on a phone in ' + language,
    async () => {
      vi.stubGlobal('innerWidth', 390);
      vi.stubGlobal('innerHeight', 844);
      const view = await mountedStage(language);
      const limits = [...view.plate()!.querySelectorAll('li[data-class]')];
      expect(
        limits.map((li) =>
          li.textContent?.includes(text(language, 'layers.class.upTo')),
        ),
      ).toEqual([true, true, true, true, true]);
      expect(view.plate()!.textContent).toContain(
        text(language, 'market.sheet.scope'),
      );
      expect(css('atlas/panels')).toMatch(
        /active-legend[^{}]+ul\s*\{[^}]*flex-wrap:\s*wrap/,
      );
    },
  );
}
it('T4 reserves the card target minimum for range ends and zone readings', () => {
  const sheet = document.createElement('style');
  sheet.textContent = css('styles/press');
  document.head.append(sheet);
  const rules = Array.from(sheet.sheet!.cssRules);
  sheet.remove();
  expect(css('styles/tokens')).toContain('--eii-target-min: 44px');
  for (const axis of ['inline', 'block']) {
    const targets = rules.flatMap((rule) =>
      rule instanceof CSSStyleRule &&
      rule.style.getPropertyValue(`min-${axis}-size`) ===
        'var(--eii-target-min)'
        ? rule.selectorText.split(',').map((s) => s.trim().replaceAll("'", '"'))
        : [],
    );
    expect(targets).toEqual([
      '.place-card .guide-limit button.chip',
      '.place-card [data-slot="multiple"] .place-value button.chip',
    ]);
  }
});

it('T9gjkop keeps the status above the choices, the steps clear, and the phone controls readable', () => {
  const layout = css('atlas/reading');
  expect(layout).toMatch(/sheet-toggle\s*\{[^}]*flex-shrink:\s*0/);
  expect(layout).toMatch(/guided-story\s*\{[^}]*padding-inline/);
  expect(css('atlas/atlas')).toMatch(
    /\.atlas-brand\s*\{[^}]*background:\s*var\(--atlas-paper\)/,
  );
  expect(css('atlas/ground-tools')).toMatch(
    /drawing-disclosure\[open\]\s*\{[^}]*overflow-y:\s*auto/,
  );
  const shell = readFileSync('src/app/MountedPublicShell.tsx', 'utf8');
  expect(shell.indexOf('{!large && layerStatus}')).toBeLessThan(
    shell.indexOf('<PublicStory'),
  );
  expect(shell).toContain('{!large && layerStatus}');
});

it('T9i asks for a press together, withholds a failed chain alone and ignores a late press', async () => {
  const service = placeService();
  registerFetch(service.fetchLike);
  let finish!: () => void;
  const gate = new Promise<void>((resolve) => {
    finish = resolve;
  });
  const waiting: string[] = [];
  let hold = true;
  vi.stubGlobal('fetch', async (path: string) => {
    const result = await service.chainFetch(path);
    if (path.endsWith('/lineage') && hold) {
      waiting.push(path);
      await gate;
    }
    return result;
  });
  const old = choosePlace({ kind: 'pin', pin: SPOT });
  await act(async () => {});
  const count = waiting.length;
  hold = false;
  await choosePlace({ kind: 'pin', pin: SECOND_SPOT });
  finish();
  await old;
  expect(count).toBeGreaterThan(2);
  expect(getArea().choice?.centre).toEqual(SECOND_SPOT);
  let lost: string;
  service.state.answer = (id, first) => {
    const reply = spotAnswer(id, { first });
    lost = reply.ids.station;
    return reply;
  };
  vi.stubGlobal('fetch', async (path: string) => {
    const reply = await service.chainFetch(path);
    return path === '/api/facts/' + lost + '/lineage'
      ? { ...reply, ok: false }
      : reply;
  });
  await choosePlace({ kind: 'pin', pin: SPOT });
  const answer = getArea().choice?.answer;
  const parts = answer?.read.slots.flatMap(
    (slot) =>
      partOf(slot, {
        language: 'en',
        registry: answer.registry,
        onOpen: vi.fn(),
      }).rows,
  );
  const view = render(<Rows rows={parts ?? []} />);
  expect(
    view.container.querySelector('[data-record="' + lost! + '"]'),
  ).toBeNull();
  expect(answer?.registry.resolve(lost!)).toEqual({
    status: 'refused',
    missing: 'fact',
  });
  expect(
    answer?.read.facts.some(
      (f) => answer.registry.resolve(f.fact_id).status === 'ready',
    ),
  ).toBe(true);
  vi.stubGlobal('fetch', async (path: string) => {
    if (path === '/api/facts/' + lost + '/lineage')
      throw new TypeError('offline');
    return service.chainFetch(path);
  });
  await choosePlace({ kind: 'pin', pin: SECOND_SPOT });
  expect(getArea().choice?.answer?.registry.resolve(lost!)).toEqual({
    status: 'refused',
    missing: 'fact',
  });
});
