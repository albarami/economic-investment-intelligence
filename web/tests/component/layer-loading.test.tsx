// @vitest-environment jsdom
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { ask } from '../../src/journeys/answer/turns';
import { MountedPublicShell } from '../../src/app/MountedPublicShell';
import type { Fact } from '../../src/facts/types';
import type { LayerPayload } from '../../src/stage/layers/payload';
import { text, type Language } from '../../src/i18n';
import { releaseAreaClient, resetArea } from '../../src/state/area-actions';
import { chainFetch, firmsChain } from '../fixtures/opening-firms-chain';
import { routeRegistry } from '../fixtures/public-route-registry';
import responses from '../fixtures/public-layer-responses.json';

afterEach(() => {
  cleanup();
  resetArea();
  releaseAreaClient();
  vi.unstubAllGlobals();
  history.replaceState(null, '', '/');
});

function open(language: Language) {
  history.replaceState(null, '', '/?lang=' + language);
  const answer = structuredClone(responses.zone_electricity_growth);
  const registry = routeRegistry(
    answer as unknown as { facts: Fact[]; payload: LayerPayload },
  );
  const chain = firmsChain();
  for (const fact of answer.facts) {
    const row = registry.resolve(fact.fact_id);
    if (row.status !== 'ready') throw new Error('fixture');
    Object.assign(chain.release, {
      release_id: fact.release_id,
      tables: [row.table],
      artefacts: [],
    });
    chain.lineages[fact.fact_id] = {
      fact_id: fact.fact_id,
      release_id: fact.release_id,
      sources: row.sources.map((s) => ({ ...s, publisherPage: null })),
      lineage: row.lineage,
      binding: {
        metricKey: row.binding.metricKey,
        presentation: 'ordinary',
        qualifiers: {},
      },
    };
  }
  const respond = chainFetch(chain);
  const first = Promise.withResolvers<Response>();
  const next = Promise.withResolvers<Response>();
  const seen: string[] = [];
  vi.stubGlobal('fetch', (path: string) => {
    seen.push(path);
    if (path === '/api/layers/zone_electricity_growth') return first.promise;
    if (path === '/api/layers/land_prices') return next.promise;
    return respond(path);
  });
  const view = render(<MountedPublicShell extractUrl={null} />);
  fireEvent.click(
    view.container.querySelector('[data-action="guided-story"]')!,
  );
  const message = () => view.container.querySelector('.layer-chooser + p');
  const draw = () =>
    view.container.querySelector('[data-part="public-layers"]');
  return { view, answer, first, next, seen, message, draw };
}

for (const language of ['en', 'ar'] as const) {
  const loading =
    language === 'en' ? 'Loading the map layer.' : 'جارٍ تحميل طبقة الخريطة.';
  const noData = text(language, 'draw.reason.noData');

  it(`shows status until the first layer is drawn (${language})`, async () => {
    const { first, answer, message, view, draw, seen } = open(language);
    expect(seen).toContain('/api/layers/zone_electricity_growth');
    expect(message()?.textContent).toBe(loading);
    expect(message()?.getAttribute('role')).toBe('status');
    await act(async () => first.resolve(Response.json(answer)));
    expect(view.queryByText(loading)).toBeNull();
    expect(view.queryByRole('alert')).toBeNull();
    expect(draw()).not.toBeNull();
  });

  it(`replaces loading with only the first request failure (${language})`, async () => {
    const { first, message, view, draw } = open(language);
    expect(message()?.textContent).toBe(loading);
    await act(async () => first.resolve(new Response(null, { status: 500 })));
    expect(view.queryByText(loading)).toBeNull();
    expect(view.queryByText(noData)).toBeNull();
    expect(view.getByRole('alert').textContent).toBe(
      text(language, 'layers.unavailable'),
    );
    expect(draw()).toBeNull();
  });

  it(`withdraws the old map on a follow-up before the new reply (${language})`, async () => {
    const { first, answer, message, draw } = open(language);
    await act(async () => first.resolve(Response.json(answer)));
    expect(draw()).not.toBeNull();
    act(() => ask({ key: 'land_prices', values: {} }));
    expect(message()?.textContent).toBe(loading);
    expect(draw()).toBeNull();
  });

  it(`shows only no data for empty land prices (${language})`, async () => {
    const { first, next, answer, message, view, draw } = open(language);
    await act(async () => first.resolve(Response.json(answer)));
    fireEvent.change(view.container.querySelector('.layer-chooser select')!, {
      target: { value: 'land_prices' },
    });
    const layer = responses.land_prices.payload.layers[0]!;
    const empty = {
      ...responses.land_prices,
      status: 'NO_DATA',
      facts: [],
      payload: {
        gazetteer_points: [],
        sources: [],
        layers: [
          {
            key: layer.key,
            visible: true,
            source_chain_fact_id: '',
            source_id: '',
            features: [],
          },
        ],
      },
    };
    await act(async () => next.resolve(Response.json(empty)));
    expect(message()?.textContent).toBe(noData);
    expect(message()?.getAttribute('role')).toBe('status');
    expect(view.queryByText(loading)).toBeNull();
    expect(view.queryByRole('alert')).toBeNull();
    expect(
      view.container.querySelector('[data-part="layer-refusal"]'),
    ).toBeNull();
    expect(draw()).toBeNull();
  });
  it(`still draws NO_DATA with features (${language})`, async () => {
    const { first, answer, view, draw } = open(language);
    answer.status = 'NO_DATA';
    await act(async () => first.resolve(Response.json(answer)));
    expect(view.queryByText(noData)).toBeNull();
    expect(draw()).not.toBeNull();
  });

  it(`keeps ok without features or classes on the map path (${language})`, async () => {
    const { first, answer, view, draw } = open(language);
    const layer = answer.payload.layers[0]!;
    layer.features = [];
    Reflect.deleteProperty(layer, 'class_breaks');
    await act(async () => first.resolve(Response.json(answer)));
    expect(view.queryByText(noData)).toBeNull();
    expect(draw()).not.toBeNull();
  });

  it(`still checks classes for ok without features (${language})`, async () => {
    const { first, answer, view } = open(language);
    answer.payload.layers[0]!.features = [];
    await act(async () => first.resolve(Response.json(answer)));
    expect(view.queryByText(noData)).toBeNull();
    expect(
      view.container
        .querySelector('[data-part="layer-refusal"]')
        ?.getAttribute('data-refusal'),
    ).toBe('class_break_invalid');
  });
}
