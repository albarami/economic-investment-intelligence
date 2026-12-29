// @vitest-environment jsdom
import { readFileSync } from 'node:fs';
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { loadPublicLayer } from '../../src/api/public-layer';
import {
  MountedPublicShell,
  PUBLIC_LAYERS,
} from '../../src/app/MountedPublicShell';
import { createRegistry, type RegistryInput } from '../../src/facts/registry';
import { text, type Language } from '../../src/i18n';
import { PublicLayers } from '../../src/stage/layers/PublicLayers';
import type { LayerPayload } from '../../src/stage/layers/payload';
import {
  dispatch,
  leaveArea,
  registerPort,
  releaseAreaClient,
  releasePort,
  resetArea,
  submitArea,
} from '../../src/state/area-actions';
import { setMotionPaused } from '../../src/state/motion';
import { fakeMap, serve } from '../fixtures/building-stage';
import permits from '../fixtures/construction-pipeline.json';
import { factId } from '../fixtures/facts';
import {
  creditSources,
  layerRegistry,
  layerSourceRow,
} from '../fixtures/layer-registry';
import { basePayload, CHAIN_ID, plain } from '../fixtures/layers';
import { registerInventedArea } from '../fixtures/mounted-story';
import { plainPort } from '../fixtures/plain-port';

const languages = ['en', 'ar'] as const;

vi.mock('../../src/api/public-layer', () => ({ loadPublicLayer: vi.fn() }));
vi.mock('../../src/stage/map-boot', () => ({
  startMap: () => fakeMap().handle,
}));

beforeEach(() => {
  vi.stubGlobal('innerWidth', 1440);
  vi.stubGlobal('innerHeight', 900);
});

afterEach(() => {
  cleanup();
  resetArea();
  releaseAreaClient();
  setMotionPaused(false);
  vi.resetAllMocks();
  vi.unstubAllGlobals();
  history.replaceState(null, '', '/');
});

function open(
  language: Language,
  extractUrl: string | null = '/SYN-map.pmtiles',
) {
  history.replaceState(null, '', '/?lang=' + language);
  serve(null);
  const request =
    Promise.withResolvers<Awaited<ReturnType<typeof loadPublicLayer>>>();
  vi.mocked(loadPublicLayer).mockReturnValue(request.promise);
  const view = render(<MountedPublicShell extractUrl={extractUrl} />);
  const stage = view.container.querySelector('.stage')!;
  expect(stage.hasAttribute('data-layer-loading')).toBe(false);
  fireEvent.click(
    view.container.querySelector('[data-action="guided-story"]')!,
  );
  const select = view.container.querySelector<HTMLSelectElement>(
    '.layer-chooser select',
  )!;
  const busy = () => stage.hasAttribute('data-layer-loading');
  return { ...view, request, select, busy };
}

function result() {
  const input = permits.registry as RegistryInput;
  return {
    input,
    registry: createRegistry(input),
    payload: structuredClone(permits.payload) as LayerPayload,
    status: 'ok' as const,
  };
}

function credits(language: Language, names: string[]) {
  const sources = creditSources(
    'src_places',
    'src_b',
    'src_c',
    'src_d',
    'src_e',
  )
    .slice(0, names.length)
    .map((source, i) => ({ ...source, publisher: names[i]! }));
  const payload = basePayload({ sources: sources.map(layerSourceRow) });
  payload.sources[0]!.publisher = [plain('Test'), plain(' Press')];
  payload.sources[0]!.sourceRelease = {
    referenceKind: 'calendar_year',
    value: '2025',
    recordId: 'INVENTED-series',
  };
  const layer = payload.layers[0]!;
  const feature = layer.features[0]!;
  layer.features = sources.map((source, i) => ({
    ...feature,
    feature_id: 'invented-' + source.sourceId,
    source_id: source.sourceId,
    fact_id: factId(i),
  }));
  const registry = layerRegistry(
    sources.map((source, i) => ({
      id: factId(i),
      metric: 'place_listing',
      table: 'pub_place',
      sources: [source],
    })),
  );
  const onOpenChain = vi.fn();
  const { container } = render(
    <PublicLayers {...{ language, payload, registry, onOpenChain }} />,
  );
  const rows = () => [
    ...container.querySelectorAll<HTMLElement>(
      'p.chain-pair[data-credit="public_places"]',
    ),
  ];
  const ids = () => rows().map((line) => line.dataset.source);
  return { rows, ids, sources, container, onOpenChain };
}

describe.each(languages)('map panel in %s', (language) => {
  it('R2 hides just the two empty options without disabling the selected layer', async () => {
    const page = open(language);
    const options = [...page.select.options];
    expect(options.map((option) => option.value)).toEqual(PUBLIC_LAYERS);
    expect(options.filter((o) => o.hidden).map((o) => o.value)).toEqual([
      'company_points',
      'fc_firms_per_tower',
    ]);
    expect(options.filter((o) => !o.hidden && !o.disabled)).toHaveLength(14);
    expect(options.some((option) => option.disabled)).toBe(false);
    fireEvent.change(page.select, { target: { value: 'company_points' } });
    expect(loadPublicLayer).toHaveBeenLastCalledWith('company_points');
    expect(page.select.value).toBe('company_points');
    vi.stubGlobal('innerWidth', 390);
    fireEvent.resize(window);
    expect([
      ...page.container.querySelectorAll('.layer-chooser option[hidden]'),
    ]).toEqual([]);
    expect(
      page.container.querySelector<HTMLSelectElement>('.layer-chooser select')!
        .value,
    ).toBe('company_points');
    await act(async () => page.request.reject(new Error('layer_refused')));
    expect(page.getByRole('alert').textContent).toBe(
      text(language, 'layers.unavailable'),
    );
  });

  it('R3 puts the chooser and status first in tab order, keeping permit months after the form', async () => {
    const { container, select, request, busy } = open(language);
    const order = () =>
      [
        ...container.querySelectorAll(
          '.layer-chooser, .layer-chooser + p, .guided-story, .public-story, [data-part="permit-months"]',
        ),
      ].map(
        (node) =>
          node.className ||
          node.getAttribute('role') ||
          node.getAttribute('data-part'),
      );
    expect(order()).toEqual([
      'layer-chooser',
      'status',
      'guided-story',
      'public-story',
    ]);
    expect(select.tabIndex).toBe(0);
    const place = () =>
      container.querySelector<HTMLInputElement>('[data-picker="place"] input')!;
    fireEvent.change(place(), { target: { value: 'Invented activity' } });
    vi.stubGlobal('innerHeight', 899);
    fireEvent.resize(window);
    expect(place().value).toBe('Invented activity');
    expect(order()).toEqual([
      'layer-chooser',
      'status',
      'guided-story',
      'public-story',
    ]);
    vi.stubGlobal('innerHeight', 900);
    fireEvent.resize(window);
    expect(place().value).toBe('Invented activity');
    expect(container.querySelector('.layer-chooser select')).toBe(select);
    fireEvent.change(select, {
      target: { value: 'construction_pipeline' },
    });
    const answer = result();
    Object.assign(answer.payload.layers[0]!, {
      month: '2025-01',
      months: ['2025-01', '2025-02'],
    });
    await act(async () => request.resolve(answer));
    expect(order()).toEqual([
      'layer-chooser',
      'guided-story',
      'public-story',
      'permit-months',
    ]);
    const next =
      Promise.withResolvers<Awaited<ReturnType<typeof loadPublicLayer>>>();
    vi.mocked(loadPublicLayer).mockReturnValueOnce(next.promise);
    fireEvent.click(
      container.querySelector(
        '[data-part="permit-months"] [aria-pressed="false"]',
      )!,
    );
    expect(loadPublicLayer).toHaveBeenLastCalledWith('construction_pipeline', {
      month_key: '2025-02',
    });
    expect(busy()).toBe(true);
    expect(order()).toEqual([
      'layer-chooser',
      'status',
      'guided-story',
      'public-story',
    ]);
    await act(async () => next.reject(new Error('month_refused')));
    expect(busy()).toBe(false);
    expect(order()).toEqual([
      'layer-chooser',
      'alert',
      'guided-story',
      'public-story',
    ]);
  });
});

describe.each(languages)('publisher lines in %s', (language) => {
  it('R4 folds only repeat publishers, preserving all five source lines and their openers', async () => {
    const a = 'Test Press';
    const b = 'Test press';
    const { rows, ids, sources, container, onOpenChain } = credits(language, [
      a,
      a,
      b,
      a,
      b,
    ]);
    const summary = language === 'en' ? 'More source lines' : 'أسطر مصادر أخرى';
    const more = () =>
      [...container.querySelectorAll('summary')].filter(
        (node) => node.textContent === summary,
      );
    expect(more()).toHaveLength(1);
    const details = more()[0]!.closest('details')!;
    const toggle = () =>
      act(async () => {
        const toggled = Promise.withResolvers<void>();
        details.addEventListener('toggle', () => toggled.resolve(), {
          once: true,
        });
        fireEvent.click(more()[0]!);
        await toggled.promise;
      });
    expect(details.open).toBe(false);
    expect(rows()).toHaveLength(5);
    const visible = () => rows().filter((row) => !details.contains(row));
    expect(visible().map((row) => row.dataset.source)).toEqual([
      'src_places',
      'src_c',
    ]);
    await toggle();
    expect(details.open).toBe(true);
    expect(ids()).toEqual(sources.map((source) => source.sourceId));
    rows().forEach((row, i) => {
      const source = sources[i]!;
      expect(row.dataset.retrieved).toBe(source.retrievalDate);
      expect(
        row.querySelector('[data-credit-field="source-publisher"]')
          ?.textContent,
      ).toBe(source.publisher);
      expect(row.textContent).toContain(source.datasetOrPage);
      const date = row.querySelector('button[data-kind="calendar_date"]')!;
      expect(date.getAttribute('data-record')).toBe(source.sourceId);
      fireEvent.click(date);
      expect(onOpenChain).toHaveBeenNthCalledWith(i + 1, factId(i));
    });
    fireEvent.click(
      rows()[0]!.querySelector('button[data-record="INVENTED-series"]')!,
    );
    expect(onOpenChain).toHaveBeenNthCalledWith(6, CHAIN_ID);
    await toggle();
    expect(details.open).toBe(false);
    expect(visible().map((row) => row.dataset.source)).toEqual([
      'src_places',
      'src_c',
    ]);
    vi.stubGlobal('innerWidth', 390);
    fireEvent.resize(window);
    expect(more()).toHaveLength(0);
    expect(ids()).toEqual(sources.map((source) => source.sourceId));
  });

  it('R4 leaves two distinct publishers in place with no disclosure', () => {
    const { rows, ids, container } = credits(language, [
      'Test Press',
      'Test press',
    ]);
    expect(container.querySelector('summary')).toBeNull();
    expect(ids()).toEqual(['src_places', 'src_b']);
    expect(rows().every((row) => !row.closest('details'))).toBe(true);
  });
});

describe.each(languages)('layer loading in %s', (language) => {
  it.each(['ready', 'empty', 'refused'])(
    'R5 removes the loading line when %s',
    async (state) => {
      const { busy, select, container, request, queryAllByText } =
        open(language);
      fireEvent.change(select, { target: { value: 'construction_pipeline' } });
      const loading = text(language, 'stage.layerLoading');
      expect(queryAllByText(loading)).toHaveLength(1);
      expect(busy()).toBe(true);
      fireEvent.click(container.querySelector('[data-control="motion"]')!);
      expect(document.documentElement.dataset.motion).toBe('reduced');
      expect(busy()).toBe(true);
      vi.stubGlobal('innerWidth', 1439);
      fireEvent.resize(window);
      expect(busy()).toBe(false);
      vi.stubGlobal('innerWidth', 1920);
      fireEvent.resize(window);
      expect(busy()).toBe(true);
      const answer = result();
      await act(async () => {
        if (state === 'refused') request.reject(new Error('layer_refused'));
        else if (state === 'empty') {
          answer.payload.layers[0]!.features = [];
          request.resolve({ ...answer, status: 'NO_DATA' });
        } else request.resolve(answer);
      });
      expect(busy()).toBe(false);
      expect(queryAllByText(loading)).toHaveLength(0);
      const message = container.querySelector('.layer-chooser + p');
      if (state === 'ready') expect(message).toBeNull();
      else
        expect(message?.textContent).toBe(
          text(
            language,
            state === 'empty' ? 'draw.reason.noData' : 'layers.unavailable',
          ),
        );
    },
  );

  it.each([
    ['holds nothing', 0],
    ['holds only municipalities without a count', 8],
  ] as const)(
    'keeps the sentence of an empty request for a permit answer that %s',
    async (_, missing) => {
      const { select, container, request } = open(language);
      fireEvent.change(select, { target: { value: 'construction_pipeline' } });
      const answer = result();
      const layer = answer.payload.layers[0]!;
      layer.features = [];
      if (missing)
        layer.not_ranked = Array.from('abcdefgh', (letter) => ({
          feature_id: 'missing-municipality:SYN-' + letter,
          reason_key: 'missing_input' as const,
          name_segments: [plain('INVENTED ' + letter)],
          ring: [
            [0, 0],
            [1, 0],
            [1, 1],
            [0, 0],
          ],
        }));
      expect(layer.not_ranked?.length ?? 0).toBe(missing);
      await act(async () => request.resolve({ ...answer, status: 'NO_DATA' }));
      const message = container.querySelector('.layer-chooser + p');
      expect(message?.textContent).toBe(
        language === 'en'
          ? 'No data for this request.'
          : 'لا توجد بيانات لهذا الطلب.',
      );
      expect(message?.getAttribute('role')).toBe('status');
      // No count stands on the map, so nothing is drawn and no key is shown.
      expect(container.querySelector('.mark-legend')).toBeNull();
      expect(container.querySelector('[data-not-ranked]')).toBeNull();
      expect(container.querySelector('[data-part="layer-refusal"]')).toBeNull();
    },
  );

  it('R5 follows the latest layer while an earlier request finishes', async () => {
    const { busy, select, request, container, queryAllByText } = open(language);
    const next =
      Promise.withResolvers<Awaited<ReturnType<typeof loadPublicLayer>>>();
    vi.mocked(loadPublicLayer).mockReturnValueOnce(next.promise);
    fireEvent.change(select, { target: { value: 'construction_pipeline' } });
    await act(async () => request.reject(new Error('layer_refused')));
    expect(busy()).toBe(true);
    expect(queryAllByText(text(language, 'stage.layerLoading'))).toHaveLength(
      1,
    );
    await act(async () => next.resolve(result()));
    expect(busy()).toBe(false);
    fireEvent.click(container.querySelector('[data-action="story-reset"]')!);
    expect(busy()).toBe(false);
    expect(queryAllByText(text(language, 'stage.layerLoading'))).toHaveLength(
      0,
    );
  });

  it('R5 marks the request even while the map asset is absent', async () => {
    const { busy, request, container } = open(language, null);
    expect(container.querySelector('.stage')?.getAttribute('data-state')).toBe(
      'asset-absent',
    );
    expect(busy()).toBe(true);
    await act(async () => request.reject(new Error('layer_refused')));
    expect(busy()).toBe(false);
  });

  it('R5 shows a pending permit request for a new drawing after a refusal', async () => {
    const { busy, select, request, queryByRole, queryAllByText } =
      open(language);
    fireEvent.change(select, { target: { value: 'construction_pipeline' } });
    await act(async () => request.reject(new Error('layer_refused')));
    expect(queryByRole('alert')?.textContent).toBe(
      text(language, 'layers.unavailable'),
    );
    const next =
      Promise.withResolvers<Awaited<ReturnType<typeof loadPublicLayer>>>();
    vi.mocked(loadPublicLayer).mockReturnValueOnce(next.promise);
    registerInventedArea();
    await act(async () => {
      const port = registerPort(plainPort(320, 320));
      dispatch({ type: 'select-tool', tool: 'polygon' });
      for (const [x, y] of [
        [40, 40],
        [180, 40],
        [180, 180],
        [40, 180],
        [40, 40],
      ] as const)
        dispatch({ type: 'pointer', pointerType: 'mouse', x, y });
      await submitArea();
      releasePort(port);
    });
    expect(loadPublicLayer).toHaveBeenLastCalledWith('construction_pipeline', {
      area_id: 'INVENTED-area',
    });
    expect(busy()).toBe(true);
    expect(queryAllByText(text(language, 'stage.layerLoading'))).toHaveLength(
      1,
    );
    vi.stubGlobal('innerWidth', 390);
    fireEvent.resize(window);
    expect(queryByRole('alert')?.textContent).toBe(
      text(language, 'layers.unavailable'),
    );
    vi.stubGlobal('innerWidth', 1440);
    fireEvent.resize(window);
    expect(busy()).toBe(true);
    const all =
      Promise.withResolvers<Awaited<ReturnType<typeof loadPublicLayer>>>();
    vi.mocked(loadPublicLayer).mockReturnValueOnce(all.promise);
    act(leaveArea);
    expect(loadPublicLayer).toHaveBeenLastCalledWith(
      'construction_pipeline',
      {},
    );
    expect(busy()).toBe(true);
    await act(async () => next.resolve(result()));
    expect(busy()).toBe(true);
    await act(async () => all.resolve(result()));
    expect(busy()).toBe(false);
  });

  it('R5 starts an empty loading line in the reading direction', async () => {
    const { container, request } = open(language);
    const line = () =>
      container.querySelector('.stage[data-layer-loading] > .layer-loading');
    expect(line()?.getAttribute('dir')).toBe(language === 'ar' ? 'rtl' : 'ltr');
    expect(line()?.getAttribute('aria-hidden')).toBe('true');
    expect(line()?.textContent).toBe('');
    await act(async () => request.resolve(result()));
    expect(container.querySelector('.layer-loading')).toBeNull();
  });
});

it('R5 keeps the line still unless both motion settings allow it', () => {
  const css = readFileSync('src/styles/answer.css', 'utf8');
  expect(
    /\.stage\[data-layer-loading\] > \.layer-loading\s*\{[^}]*inset-block-start: 0;/.test(
      css,
    ),
  ).toBe(true);
  expect(css).toMatch(
    /@media \(prefers-reduced-motion: no-preference\)\s*\{\s*:root\[data-motion='full'\] \.stage\[data-layer-loading\] > \.layer-loading\s*\{[^}]*animation: layer-loading /,
  );
  expect(css.match(/animation: layer-loading /g)).toHaveLength(1);
  expect(css).toMatch(
    /@keyframes layer-loading\s*\{\s*from\s*\{\s*inset-inline-start: 0;\s*\}\s*to\s*\{\s*inset-inline-start: 75%;/,
  );
});
