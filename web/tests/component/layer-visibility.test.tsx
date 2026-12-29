// @vitest-environment jsdom
import {
  act,
  cleanup,
  fireEvent,
  render,
  within,
} from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import * as layers from '../../src/api/public-layer';
import * as opening from '../../src/api/public-opening';
import { MountedPublicShell } from '../../src/app/MountedPublicShell';
import { createRegistry, type RegistryInput } from '../../src/facts/registry';
import type { Fact } from '../../src/facts/types';
import { text, type Language } from '../../src/i18n';
import { ask, back } from '../../src/journeys/answer/turns';
import * as boot from '../../src/stage/map-boot';
import type { LayerPayload } from '../../src/stage/layers/payload';
import '../../src/stage/layers/overlay';
import { publishSelection } from '../../src/stage/layers/selection';
import {
  dispatch,
  registerPort,
  releaseAreaClient,
  releasePort,
  resetArea,
  selectedAreaRequest,
  submitArea,
} from '../../src/state/area-actions';
import { getArea } from '../../src/state/store';
import { heightsBody } from '../fixtures/building-heights';
import { fakeMap, serve } from '../fixtures/building-stage';
import permits from '../fixtures/construction-pipeline.json';
import { registerInventedArea } from '../fixtures/mounted-story';
import { chainFetch, firmsChain } from '../fixtures/opening-firms-chain';
import { plainPort } from '../fixtures/plain-port';
import { contextInput, contextPayloads } from '../fixtures/public-context';
import responses from '../fixtures/public-layer-responses.json';
import { routeInput } from '../fixtures/public-route-registry';

vi.mock('../../src/stage/map-boot', () => ({ startMap: vi.fn() }));

type Reply = Awaited<ReturnType<typeof layers.loadPublicLayer>>;
const words = {
  en: [
    'Hide layer',
    'Show layer',
    'No layers selected',
    'Layer hidden.',
    'Layer shown.',
  ],
  ar: [
    'إخفاء الطبقة',
    'إظهار الطبقة',
    'لم تحدّد أي طبقة',
    'تم إخفاء الطبقة.',
    'تم إظهار الطبقة.',
  ],
} as const;

afterEach(() => {
  cleanup();
  resetArea();
  releaseAreaClient();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  history.replaceState(null, '', '/');
});

function reply(key: keyof typeof responses | 'construction_pipeline'): Reply {
  if (key === 'construction_pipeline') {
    const { registry, payload } = structuredClone(permits);
    const input = registry as RegistryInput;
    return {
      status: 'ok',
      input,
      registry: createRegistry(input),
      payload: payload as LayerPayload,
    };
  }
  const body = structuredClone(responses[key]) as unknown as {
    facts: Fact[];
    payload: LayerPayload;
  };
  const input = routeInput(body);
  for (const row of body.payload.layers[0]!.features) {
    if (row.deal_count_fact_id)
      input.facts.find(
        ({ fact }) => fact.fact_id === row.deal_count_fact_id,
      )!.metricKey = 'district_sale_count';
  }
  return {
    status: 'ok',
    input,
    registry: createRegistry(input),
    payload: body.payload,
  };
}

function page(language: Language = 'en', width = 1440) {
  history.replaceState(null, '', '/?lang=' + language);
  vi.stubGlobal('innerWidth', width);
  vi.stubGlobal('innerHeight', 900);
  serve(heightsBody());
  const { handle } = fakeMap();
  const camera: boot.CameraState = {
    center: [0.4, 0.7],
    zoom: 13,
    bearing: 32,
    pitch: 27,
  };
  handle.cameraState = () => camera;
  handle.camera = vi.fn();
  handle.restoreCamera = vi.fn();
  vi.mocked(boot.startMap).mockClear().mockResolvedValue(handle);
  const load = vi
    .spyOn(layers, 'loadPublicLayer')
    .mockImplementation(() => Promise.withResolvers<Reply>().promise);
  const { container } = render(
    <MountedPublicShell extractUrl="/SYN-map.pmtiles" />,
  );
  const find = (selector: string) =>
    container.querySelector<HTMLElement>(selector);
  const press = (selector: string) => fireEvent.click(find(selector)!);
  const select = () =>
    container.querySelector<HTMLSelectElement>('.layer-chooser select')!;
  const choose = (value: string) =>
    fireEvent.change(select(), { target: { value } });
  const drawn = () =>
    vi.mocked(handle.mountOverlay).mock.lastCall?.[0].getPayloadLayers?.();
  const menu = () => find('.layer-chooser')!;
  // A missing action leaves the map untouched. Each case asserts the result,
  // and T6 also requires both named buttons to be reachable in tab order.
  function visibility(name: string = words[language][0]) {
    const details = menu().closest('details');
    if (details && !details.open)
      fireEvent.click(details.querySelector('summary')!);
    return within(menu()).queryByRole('button', { name });
  }
  function toggle(name?: string) {
    const button = visibility(name);
    if (button) fireEvent.click(button);
  }
  function guided() {
    load.mockClear();
    press('[data-action="guided-story"]');
  }
  return {
    container,
    find,
    press,
    select,
    choose,
    drawn,
    menu,
    visibility,
    toggle,
    guided,
    load,
    handle,
  };
}

describe.each(['en', 'ar'] as const)('layer visibility in %s', (language) => {
  const [hide, show, none, hidden, shown] = words[language];

  it.each([
    'health_centres',
    'zone_electricity_growth',
    'night_lights',
  ] as const)(
    'T1 takes %s off the map with its key, label, table and credit',
    async (key) => {
      const p = page(language);
      const answer = reply(key);
      p.load.mockResolvedValue(answer);
      p.press('[data-action="atlas-layers"]');
      await act(async () => {
        p.press('[data-open-layer="' + key + '"]');
      });
      const legend =
        key === 'health_centres' ? '.mark-legend' : '.active-legend';
      const credit = '[data-credit="' + key + '"]';
      const ground = () => p.find('[data-part="attribution"]')?.textContent;
      expect(ground()).toContain(text(language, 'stage.attribution'));
      const base = ground();
      expect(p.drawn()?.length).toBeGreaterThan(0);
      expect(p.find(legend)).not.toBeNull();
      expect(p.find(credit)).not.toBeNull();
      if (key === 'health_centres') {
        act(() =>
          publishSelection(answer.payload.layers[0]!.features[0]!.feature_id),
        );
        expect(p.find('[data-label="name"]')).not.toBeNull();
      } else {
        p.press('.legend-more summary');
        p.press('[data-action="show-as-table"]');
        expect(p.find('.stage table')).not.toBeNull();
      }
      const hour = p.find(
        '[data-clock] input[type="range"]',
      ) as HTMLInputElement;
      const before = hour.value;
      expect(p.find('.stage-credits button')).not.toBeNull();
      await act(async () => {
        p.toggle();
      });
      expect(p.find(legend)?.className).toBeUndefined();
      expect(p.find(credit)?.dataset.credit).toBeUndefined();
      expect(p.drawn()).toEqual([]);
      expect(
        p.find(
          '.layer-inspector, [data-label="name"], .stage table, [data-part="night-legend"]',
        ),
      ).toBeNull();
      expect(p.container.textContent).not.toContain(
        text(language, 'draw.reason.noData'),
      );
      expect(ground()).toBe(base);
      expect(p.find('.stage-credits button')).not.toBeNull();
      expect(hour.value).toBe(before);
      expect(p.find('.layer-chooser summary')?.textContent).toBe(none);
    },
  );

  it.each([390, 1440])(
    'T6 supports the keyboard in both menus at %i',
    async (width) => {
      const p = page(language, width);
      p.load.mockResolvedValue(reply('zone_electricity_growth'));
      await act(async () => {
        p.guided();
      });
      for (const folded of [false, true]) {
        if (folded) {
          p.press('[data-control="reset"]');
          await act(async () => ask({ key: 'electricity_growth', values: {} }));
        }
        expect(p.menu().matches('details')).toBe(folded);
        const button = p.visibility(hide)!;
        expect(button, hide).toBeInstanceOf(HTMLButtonElement);
        expect(
          within(p.menu()).queryByRole('button', {
            name: hide,
            description: text(language, 'layers.name.zone_electricity_growth'),
          }),
        ).toBe(button);
        expect(button.tabIndex).toBe(0);
        const status = () =>
          [...p.menu().querySelectorAll('[role="status"]')].map(
            (node) => node.textContent,
          );
        expect(status()).toEqual(['']);
        button.focus();
        fireEvent.keyDown(button, { key: 'ArrowLeft' });
        fireEvent.keyDown(button, { key: ' ', repeat: true });
        expect(status()).toEqual(['']);
        expect(p.menu().matches('details[open]')).toBe(folded);
        await act(async () => {
          fireEvent.keyDown(button, { key: ' ' });
        });
        expect(p.visibility(show)).toBe(button);
        expect(document.activeElement).toBe(button);
        expect(p.menu().textContent).toContain(none);
        expect(status()).toEqual([hidden]);
        await act(async () => {
          fireEvent.keyDown(button, { key: 'Enter' });
        });
        expect(p.visibility(hide)).toBe(button);
        expect(document.activeElement).toBe(button);
        expect(p.menu().textContent).not.toContain(none);
        expect(status()).toEqual([shown]);
        if (folded) {
          fireEvent.keyDown(button, { key: 'Escape' });
          expect(p.menu().hasAttribute('open')).toBe(false);
          expect(document.activeElement).toBe(p.find('.layer-chooser summary'));
        }
      }
    },
  );

  it('T7 keeps the untouched menu, loading text and requests', async () => {
    const p = page(language);
    const pending = Promise.withResolvers<Reply>();
    p.load.mockReturnValueOnce(pending.promise);
    p.guided();
    expect(p.select().value).toBe('zone_electricity_growth');
    expect(p.find('.layer-chooser + p')?.textContent).toBe(
      text(language, 'stage.layerLoading'),
    );
    await act(async () => pending.resolve(reply('zone_electricity_growth')));
    expect(p.find('.active-legend')?.dataset.layer).toBe(
      'zone_electricity_growth',
    );
    p.choose('construction_pipeline');
    expect(p.load.mock.calls).toEqual([
      ['zone_electricity_growth'],
      ['construction_pipeline', {}],
    ]);
    expect(p.find('.layer-chooser + p')?.textContent).toBe(
      text(language, 'stage.layerLoading'),
    );
    expect(p.container.textContent).not.toContain(none);
  });
});

type Page = ReturnType<typeof page>;

async function draw(kind: 'polygon' | 'radius') {
  registerInventedArea();
  const port = registerPort(plainPort(320, 320));
  await act(async () => {
    dispatch({ type: 'select-tool', tool: kind });
    const vertices =
      kind === 'radius'
        ? [[120, 160]]
        : [
            [30, 60],
            [210, 60],
            [210, 230],
            [30, 60],
          ];
    for (const [x, y] of vertices)
      dispatch({ type: 'pointer', pointerType: 'mouse', x: x!, y: y! });
    if (kind === 'radius')
      dispatch({ type: 'preset', mode: 'distance', cutoff: 250 });
    await submitArea();
  });
  expect(getArea().presented?.showLayers).toBe(true);
  return port;
}

it('T2 does not request hidden permits on drawing, language or theme change', async () => {
  const p = page();
  await act(async () => p.guided());
  p.choose('construction_pipeline');
  expect(p.load).toHaveBeenLastCalledWith('construction_pipeline', {});
  p.load.mockClear();
  p.toggle();
  const port = await draw('polygon');
  expect(getArea().areaId).toBe('INVENTED-area');
  expect(p.load).not.toHaveBeenCalled();
  for (const control of ['language', 'theme-dark']) {
    await act(async () => {
      p.press('[data-control="' + control + '"]');
    });
    expect(p.load).not.toHaveBeenCalled();
    expect(p.menu().textContent).toContain(words.ar[2]);
  }
  expect(location.search).toBe('?lang=ar&theme=dark');
  p.toggle(words.ar[1]);
  expect(p.load.mock.calls).toEqual([
    ['construction_pipeline', { area_id: 'INVENTED-area' }],
  ]);
  releasePort(port);
});

it.each(['mapped', 'manual'])(
  'T2 drawing beside an answer keeps %s permits hidden',
  async (choice) => {
    const p = page();
    const key = choice === 'manual' ? 'health_centres' : 'building_permits';
    await act(async () => ask({ key, values: {} }));
    if (choice === 'manual') p.choose('construction_pipeline');
    expect(p.load).toHaveBeenLastCalledWith('construction_pipeline', {});
    p.toggle();
    p.load.mockClear();
    const port = await draw('polygon');
    expect(getArea().areaId).toBe('INVENTED-area');
    expect(p.load).not.toHaveBeenCalled();
    expect(p.menu().textContent).toContain(words.en[2]);
    p.toggle(words.en[1]);
    expect(p.load.mock.calls).toEqual([
      ['construction_pipeline', { area_id: 'INVENTED-area' }],
    ]);
    releasePort(port);
  },
);

it('T2 a late failure cannot replace the fresh drawing after Show', async () => {
  const p = page();
  const pending = Promise.withResolvers<Reply>();
  p.load.mockReturnValueOnce(pending.promise);
  await act(async () => p.guided());
  p.toggle();
  expect(p.find('[data-layer-loading]')?.className).toBeUndefined();
  p.load.mockResolvedValueOnce(reply('zone_electricity_growth'));
  await act(async () => p.toggle('Show layer'));
  const key = () => p.find('.active-legend')?.dataset.layer;
  expect(key()).toBe('zone_electricity_growth');
  await act(async () => pending.reject(new Error('layer_refused')));
  expect(key()).toBe('zone_electricity_growth');
  expect(p.find('.layer-chooser + [role="alert"]')).toBeNull();
});

it.each(['success', 'failure'])(
  'T2 ignores a late %s with no loading or refusal left',
  async (outcome) => {
    const p = page();
    const pending = Promise.withResolvers<Reply>();
    p.load.mockReturnValueOnce(pending.promise);
    await act(async () => p.guided());
    expect(p.find('[data-layer-loading]')).not.toBeNull();
    p.toggle();
    expect(
      p.find('[data-layer-loading], .layer-chooser + p')?.className,
    ).toBeUndefined();
    const before = p.container.textContent;
    await act(async () => {
      if (outcome === 'success')
        pending.resolve(reply('zone_electricity_growth'));
      else pending.reject(new Error('layer_refused'));
    });
    expect(
      p.find('.active-legend, .layer-inspector, [role="alert"]'),
    ).toBeNull();
    expect(p.container.textContent).toBe(before);
    expect(p.load).toHaveBeenCalledTimes(1);
  },
);

it.each(['refused', 'empty'])(
  'T2 clears an already %s layer on a phone',
  async (outcome) => {
    const p = page('en', 390);
    if (outcome === 'refused')
      p.load.mockRejectedValueOnce(new Error('layer_refused'));
    else {
      const empty = reply('zone_electricity_growth');
      empty.payload.layers[0]!.features = [];
      p.load.mockResolvedValueOnce({ ...empty, status: 'NO_DATA' });
    }
    await act(async () => {
      p.guided();
    });
    const message = text(
      'en',
      outcome === 'refused' ? 'layers.unavailable' : 'draw.reason.noData',
    );
    expect(p.find('.layer-chooser + p')?.textContent).toBe(message);
    p.toggle();
    expect(p.container.textContent).not.toContain(message);
    expect(p.find('.layer-chooser + p')).toBeNull();
    const pending = Promise.withResolvers<Reply>();
    p.load.mockReturnValueOnce(pending.promise);
    p.toggle('Show layer');
    expect(p.container.textContent).not.toContain(message);
    await act(async () => pending.reject(new Error('layer_refused')));
    expect(p.find('.layer-chooser + [role="alert"]')?.textContent).toBe(
      text('en', 'layers.unavailable'),
    );
    expect(p.menu().textContent).not.toContain(words.en[4]);
  },
);

it.each(['layer', 'release', 'lineage'])(
  'T2 stops source requests after hiding during the %s read',
  async (step) => {
    const p = page('en', 390);
    await act(async () => {
      p.guided();
    });
    p.load.mockRestore();
    const chain = firmsChain();
    const respond = chainFetch(chain);
    const stop = {
      layer: '/api/layers/fc_firms_per_tower',
      release: '/api/release',
      lineage: '/api/facts/' + chain.layer.facts[0]!.fact_id + '/lineage',
    }[step];
    const waiting = Promise.withResolvers<void>();
    const requests: string[] = [];
    vi.stubGlobal('fetch', async (path: string) => {
      requests.push(path);
      if (path === stop) await waiting.promise;
      return respond(path);
    });
    await act(async () => {
      p.choose('fc_firms_per_tower');
    });
    expect(requests.at(-1)).toBe(stop);
    const sent = [...requests];
    p.toggle();
    await act(async () => waiting.resolve());
    expect(requests).toEqual(sent);
    expect(p.find('.layer-inspector, [role="alert"]')).toBeNull();
  },
);

async function story() {
  const p = page();
  const input = contextInput();
  const electricity = structuredClone(responses.zone_electricity_growth);
  for (const fact of electricity.facts)
    fact.release_id = input.releases[0]!.releaseId;
  const body = electricity as unknown as {
    facts: Fact[];
    payload: LayerPayload;
  };
  const registry = routeInput(body);
  p.load.mockResolvedValueOnce({
    status: 'ok',
    payload: body.payload,
    registry: createRegistry(registry),
    input: registry,
  });
  vi.spyOn(opening, 'runPublicStory').mockResolvedValue({
    chosenArea: 'INVENTED-area',
    input,
    cards: [contextPayloads[0]!],
    accountingPassed: true,
    rings: null,
  });
  await act(async () => {
    p.guided();
  });
  const port = await draw('radius');
  await act(async () => {
    p.press('[data-action="story-next"]');
  });
  expect(p.find('[data-context-family]')).not.toBeNull();
  return { ...p, port };
}

function source(p: Page, selector: string) {
  p.press(selector);
  const chain = p.find('.drawer [data-part="why"]');
  expect(chain?.querySelector('[data-part="source"]')).toBeTruthy();
  const content = chain!.textContent;
  p.press('.drawer-close');
  return content;
}

it('T3 keeps area, answer, pin, outline, figure, source, camera and hour', async () => {
  const p = await story();
  const hour = p.find('[data-clock] input[type="range"]') as HTMLInputElement;
  fireEvent.change(hour, { target: { value: '0.25' } });
  const card = '[data-context-family]';
  const chip = card + ' button[data-fact-chip="value"]';
  const snapshot = () => ({
    answer: getArea().presented,
    request: selectedAreaRequest(),
    id: getArea().pointAreaId,
    pin: getArea().ownPin,
    session: getArea().session,
    outline: p.find('[data-part="outline"]')?.outerHTML,
    marker: p.find('[data-part="pin"]')?.outerHTML,
    figure: p.find(chip)?.outerHTML,
    card: p.find(card)?.textContent,
    source: source(p, chip),
    camera: p.handle.cameraState!(),
    hour: hour.value,
    light: vi.mocked(p.handle.setClock!).mock.lastCall,
    scene: p.find('.opening-app')?.dataset.openingScene,
    view: p.find('.shell')?.dataset.sheetExpanded,
  });
  const before = structuredClone(snapshot());
  expect(before.marker).toBeTruthy();
  expect(before.outline).toBeTruthy();
  expect(before.pin).not.toBeNull();
  expect(before.hour).toBe('0.25');
  expect(getArea().filtered).not.toBeNull();
  await act(async () => {
    p.toggle();
  });
  expect(getArea().presented).toEqual(before.answer);
  expect(getArea().filtered?.layers.map((row) => row.key)).toBeUndefined();
  expect(snapshot()).toEqual(before);
  expect(p.handle.camera).not.toHaveBeenCalled();
  expect(p.handle.restoreCamera).not.toHaveBeenCalled();
  expect(boot.startMap).toHaveBeenCalledTimes(1);
  releasePort(p.port);
});

it('T3 keeps the chosen district figures and their chain beside a hidden guide', async () => {
  const p = page();
  p.load.mockResolvedValue(reply('land_prices'));
  await act(async () => ask({ key: 'land_prices', values: {} }));
  p.press('[data-guide-slot="first"] summary');
  p.press('[data-guide-slot="first"] [data-district-id]');
  const price = '.atlas-guide .guide-prices button';
  const before = p.find(price)!.outerHTML;
  const chain = source(p, price);
  await act(async () => {
    p.toggle();
  });
  expect(p.find('.active-legend')?.dataset.layer).toBeUndefined();
  expect(p.find(price)?.outerHTML).toBe(before);
  expect(source(p, price)).toBe(chain);
  p.load.mockResolvedValueOnce(reply('land_prices'));
  await act(async () => p.toggle('Show layer'));
  expect(p.find(price)?.outerHTML).toBe(before);
  expect(source(p, price)).toBe(chain);
});

it('T4 checks the release again and gives the existing change notice', async () => {
  const p = await story();
  p.toggle();
  p.load.mockResolvedValueOnce(reply('zone_electricity_growth'));
  await act(async () => {
    p.toggle('Show layer');
  });
  expect(p.find('.release-update [role="status"]')?.textContent).toBe(
    text('en', 'opening.updated'),
  );
  expect(p.find('[data-context-family]')).toBeNull();
  releasePort(p.port);
});

it.each(['land_prices', 'property_prices', 'construction_pipeline'] as const)(
  'T4 restores %s and its non-default choices with one fresh request',
  async (key) => {
    const p = page();
    p.guided();
    const answer = reply(key);
    const permit = key === 'construction_pipeline';
    if (permit)
      Object.assign(answer.payload.layers[0]!, {
        month: '2025-01',
        months: ['2025-01', '2025-02'],
      });
    p.load.mockResolvedValue(answer);
    await act(async () => {
      p.choose(key);
    });
    const section = {
      land_prices: 'land-use',
      property_prices: 'property-sales',
      construction_pipeline: 'permit-months',
    }[key];
    const part = '[data-part="' + section + '"]';
    if (permit) answer.payload.layers[0]!.month = '2025-02';
    const active = () =>
      [...p.container.querySelectorAll(part + ' [aria-pressed="true"]')].map(
        (button) => button.textContent,
      );
    const initial = active();
    const choices = key === 'property_prices' ? 3 : 1;
    for (let index = 0; index < choices; index++) {
      const groups = p.container.querySelectorAll(part + ' [role="group"]');
      const group = groups[index] ?? p.find(part)!;
      await act(async () => {
        fireEvent.click(group.querySelector('[aria-pressed="false"]')!);
      });
    }
    const before = active();
    expect(before).toHaveLength(choices);
    expect(before).not.toEqual(initial);
    p.load.mockClear();
    const next = Promise.withResolvers<Reply>();
    p.load.mockReturnValueOnce(next.promise);
    await act(async () => {
      p.toggle();
    });
    expect(p.find(part)?.dataset.part).toBeUndefined();
    expect(p.load).not.toHaveBeenCalled();
    p.toggle('Show layer');
    expect(p.load.mock.calls).toEqual([
      permit ? [key, { month_key: '2025-02' }] : [key],
    ]);
    expect(p.find(part)?.dataset.part).toBeUndefined();
    expect(p.menu().textContent).not.toContain(words.en[4]);
    expect(p.find('.layer-chooser + [role="status"]')).toBeNull();
    await act(async () => next.resolve(answer));
    expect(p.select().value).toBe(key);
    expect(active()).toEqual(before);
    expect(p.menu().querySelector('[role="status"]')?.textContent).toBe(
      words.en[4],
    );
  },
);

it('T5 scopes hiding to this turn, including a fresh turn on Back', async () => {
  const p = page();
  p.load.mockResolvedValueOnce(reply('health_centres'));
  await act(async () => ask({ key: 'health_centres', values: {} }));
  p.toggle();
  expect(p.find('.layer-inspector')?.className).toBeUndefined();
  p.load.mockClear();
  p.load.mockResolvedValueOnce(reply('rail_plan'));
  await act(async () => ask({ key: 'planned_rail', values: {} }));
  expect(p.load.mock.calls).toEqual([['rail_plan']]);
  expect(p.find('[data-credit="rail_plan"]')).not.toBeNull();
  p.load.mockResolvedValueOnce(reply('health_centres'));
  await act(async () => back());
  expect(p.select().value).toBe('health_centres');
  expect(p.find('[data-credit="health_centres"]')).not.toBeNull();
});

it('T5 another choice shows it and Start over restores the guided default', async () => {
  const p = page();
  p.press('[data-action="atlas-layers"]');
  p.press('[data-open-layer="rail_plan"]');
  p.toggle();
  expect(p.menu().textContent).toContain(words.en[2]);
  p.load.mockClear();
  p.load.mockResolvedValueOnce(reply('health_centres'));
  await act(async () => {
    p.choose('health_centres');
  });
  expect(p.load.mock.calls).toEqual([['health_centres']]);
  expect(p.find('[data-credit="health_centres"]')).not.toBeNull();
  p.toggle();
  p.press('[data-control="reset"]');
  expect(p.find('.layer-chooser')).toBeNull();
  p.load.mockResolvedValueOnce(reply('zone_electricity_growth'));
  await act(async () => {
    p.guided();
  });
  expect(p.load.mock.calls).toEqual([['zone_electricity_growth']]);
  expect(p.find('.active-legend')?.dataset.layer).toBe(
    'zone_electricity_growth',
  );
});

it('T2 a late layer cannot withdraw the answer or announce a release change', async () => {
  const p = await story();
  const pending = Promise.withResolvers<Reply>();
  p.load.mockReturnValueOnce(pending.promise);
  p.choose('health_centres');
  p.toggle();
  await act(async () => pending.resolve(reply('health_centres')));
  expect(p.find('.release-update')?.textContent).toBeUndefined();
  expect(p.find('[data-context-family]')).not.toBeNull();
  releasePort(p.port);
});

it('T5 Back from a hidden manual choice shows the question layer', async () => {
  const p = page();
  p.load.mockResolvedValueOnce(reply('health_centres'));
  await act(async () => ask({ key: 'health_centres', values: {} }));
  p.load.mockResolvedValueOnce(reply('rail_plan'));
  await act(async () => {
    p.choose('rail_plan');
  });
  p.toggle();
  expect(p.find('[data-credit="rail_plan"]')?.dataset.credit).toBeUndefined();
  p.load.mockResolvedValueOnce(reply('health_centres'));
  await act(async () => {
    p.press('[data-action="answer-back"]');
  });
  expect(p.find('[data-credit="health_centres"]')).not.toBeNull();
  expect(p.menu().textContent).not.toContain(words.en[2]);
});

it.each(['refused', 'empty'])(
  'T4 does not announce a restored layer when the map is %s',
  async (outcome) => {
    const p = page();
    p.load.mockResolvedValueOnce(reply('zone_electricity_growth'));
    await act(async () => p.guided());
    expect(p.find('.active-legend')).not.toBeNull();
    p.toggle();
    expect(p.find('.active-legend')?.dataset.layer).toBeUndefined();
    const result = reply('zone_electricity_growth');
    result.payload.layers[0]!.features = [];
    if (outcome === 'empty') result.status = 'NO_DATA';
    p.load.mockResolvedValueOnce(result);
    await act(async () => p.toggle('Show layer'));
    if (outcome === 'refused')
      expect(p.find('[data-part="layer-refusal"]')?.dataset.refusal).toBe(
        'class_break_invalid',
      );
    else
      expect(p.find('.layer-chooser + [role="status"]')?.textContent).toBe(
        text('en', 'draw.reason.noData'),
      );
    expect(p.menu().querySelector('[role="status"]')?.textContent).toBe('');
  },
);
