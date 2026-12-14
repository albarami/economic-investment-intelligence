import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  mergeInputs,
  readStoryFrames,
  storySelection,
  runPublicStory,
  loadBusyness,
  listedPlaceKey,
} from '../../src/api/public-opening';
import { loadRegistryInput } from '../../src/api/release';
import { catalogue } from '../../src/brief/catalogue';
import { createRegistry } from '../../src/facts/registry';
import { completeInput, factId } from '../fixtures/facts';
import { contextInput } from '../fixtures/public-context';
import type { Fact } from '../../src/facts/types';
import type { LayerFeature } from '../../src/stage/layers/payload';

const checks = {
  Sources: true,
  Assumptions: true,
  'Nothing invented': true,
  Scope: true,
  'Limits stated': true,
};
function frames(): { kind: string; data: unknown }[] {
  return [
    { kind: 'evidence', data: { kind: 'night_lights', facts: [] } },
    {
      kind: 'receipt',
      data: { 'Checked before display': { ...checks }, egress: [] },
    },
    { kind: 'status', data: { writer: 'template' } },
    { kind: 'narrative', data: 'never rendered prose' },
    {
      kind: 'done',
      data: {
        brief: {
          catalogue_version: catalogue.version,
          headline_key: 'foundation_headline',
          decision_template_key: 'foundation_decision',
        },
      },
    },
  ];
}
function stream(items: ReturnType<typeof frames>) {
  return items
    .map(
      (frame) =>
        `event: ${frame.kind}\r\ndata: ${JSON.stringify(frame.data)}\r\n\r\n`,
    )
    .join('');
}
afterEach(() => vi.unstubAllGlobals());

describe('Public opening accounting boundary', () => {
  it('accepts the template stream only after the receipt and done', () => {
    expect(
      readStoryFrames(stream(frames())).map((frame) => frame.kind),
    ).toContain('done');
  });
  it.each([
    'Sources',
    'Assumptions',
    'Nothing invented',
    'Scope',
    'Limits stated',
  ])('refuses a planted failed %s check', (check) => {
    const broken = stream(frames()).replace(
      `"${check}":true`,
      `"${check}":false`,
    );
    expect(() => readStoryFrames(broken)).toThrow('story_refused');
  });
  it.each([
    'early',
    'egress',
    'model',
    'incomplete',
    'catalogue',
    'unknown-event',
    'error',
    'headline',
    'decision',
    'nonterminal-brief',
  ])('refuses planted %s frames', (plant) => {
    let broken = stream(frames());
    if (plant === 'early')
      broken = 'event: narrative\ndata: "early"\n\n' + broken;
    if (plant === 'egress')
      broken = broken.replace('"egress":[]', '"egress":["attempt"]');
    if (plant === 'model')
      broken = broken.replace('"writer":"template"', '"writer":"model"');
    if (plant === 'incomplete') broken = stream(frames().slice(0, -1));
    if (plant === 'catalogue')
      broken = broken.replace(catalogue.version, 'INVENTED-foreign');
    if (plant === 'unknown-event')
      broken = broken.replace('event: evidence', 'event: tool_argument');
    if (plant === 'error')
      broken = broken.replace('event: evidence', 'event: error');
    if (plant === 'headline')
      broken = broken.replace('foundation_headline', 'INVENTED-headline');
    if (plant === 'decision')
      broken = broken.replace('foundation_decision', 'INVENTED-decision');
    if (plant === 'nonterminal-brief')
      broken = broken.replace('event: done', 'event: status');
    expect(() => readStoryFrames(broken)).toThrow('story_refused');
  });
  it('shares one original fact binding across the merged registry', () => {
    const input = completeInput();
    const combined = mergeInputs([input, input]);
    expect(combined.facts).toHaveLength(input.facts.length);
    const registry = createRegistry(combined);
    const answer = registry.resolve(input.facts[0]!.fact.fact_id);
    expect(answer.status).toBe('ready');
    if (answer.status === 'ready') expect(answer.binding).toBe(input.facts[0]);
  });
  it('rejects conflicting facts rather than choosing a version', () => {
    const input = completeInput();
    const changed = structuredClone(input);
    changed.facts[0]!.fact.value = 999;
    expect(() => mergeInputs([input, changed])).toThrow('chain_conflict');
  });
  it('rejects a story and map from different releases', () => {
    const original = completeInput();
    const foreign = structuredClone(original);
    foreign.releases[0]!.releaseId = 'INVENTED-foreign';
    expect(() => mergeInputs([original, foreign])).toThrow('chain_conflict');
  });
  it.each(['distance', 'walk', 'drive'] as const)(
    'keeps the explicitly chosen %s mode and cutoff',
    async (mode) => {
      const selected = {
        latitude: 1,
        longitude: 2,
        mode,
        cutoff: mode === 'distance' ? 500 : 15,
      };
      expect(await storySelection(selected)).toEqual({
        pin: { lat: 1, lon: 2 },
        mode,
        cutoff: selected.cutoff,
      });
    },
  );
  it('keeps a registered selected shape instead of a default pin', async () => {
    expect(await storySelection({ shape_id: 'shape-INVENTED' })).toEqual({
      shape_id: 'shape-INVENTED',
    });
  });
});

/** Complete HTTP chains, independent from the evidence/tool identity comparison. */
function transport() {
  const input = contextInput();
  const fact = input.facts[0]!.fact;
  const items = frames();
  items[0] = {
    kind: 'evidence',
    data: {
      kind: 'night_lights',
      facts: [fact],
      fact_ids: [fact.fact_id],
      area_id: 'INVENTED-area',
    },
  };
  const reply = {
    startStatus: 202,
    started: {
      answer_id: 'abc-def',
      events_url: '/api/answers/abc-def/events',
    },
    items,
    toolFacts: [fact],
    entries: [
      {
        status: 'OK',
        fact_id: input.facts[1]!.fact.fact_id,
        retrieved_on: '2026-01-01',
        provider_updated_on: null,
        weekday: 'monday',
        hour: '9',
      },
    ],
  };
  const release = {
    release_id: fact.release_id,
    release_kind: 'public_only',
    rules_version_id: 'INVENTED-rules',
    tables: input.tables,
    artefacts: [
      {
        releaseId: fact.release_id,
        path: 'INVENTED/artefact.bin',
        sha256: 'ab'.repeat(32),
      },
    ],
    hour_keys: [],
    day_keys: [],
    month_keys: [],
    basemap_url: null,
  };
  const fetch = vi.fn(async (path: string) => {
    if (path === '/api/playbooks/site_check')
      return new Response(JSON.stringify(reply.started), {
        status: reply.startStatus,
      });
    if (
      path === '/api/answers/abc-def/events' ||
      path === '/api/answers/def-abc/events'
    )
      return new Response(stream(reply.items));
    if (path === '/api/tools/night_lights')
      return Response.json({
        tool: 'night_lights',
        status: 'OK',
        facts: reply.toolFacts,
      });
    if (path === '/api/tools/venue_busyness')
      return Response.json({
        tool: 'venue_busyness',
        status: 'OK',
        facts: input.facts.map((row) => row.fact),
        payload: { entries: reply.entries },
      });
    if (path === '/api/release') return Response.json(release);
    const binding = input.facts.find(
      (row) => path === '/api/facts/' + row.fact.fact_id + '/lineage',
    );
    if (!binding) throw new Error('unexpected_fixture_route');
    return Response.json({
      fact_id: binding.fact.fact_id,
      release_id: binding.fact.release_id,
      lineage: input.lineages.find(
        (row) => row.lineageId === binding.fact.lineage_ref,
      ),
      sources: input.sources,
      binding: {
        metricKey: binding.metricKey,
        presentation: binding.presentation,
        qualifiers: binding.qualifiers ?? {},
      },
    });
  });
  vi.stubGlobal('fetch', fetch);
  return { input, fact, reply, fetch };
}
const selected = { shape_id: 'INVENTED-shape' };

describe('runPublicStory refusals', () => {
  it('returns the exact accounted fact with its complete chain', async () => {
    const { fact, fetch } = transport();
    const answer = await runPublicStory('INVENTED-activity', 'en', selected);
    expect(answer.accountingPassed).toBe(true);
    expect(answer.cards).toEqual([
      { family: 'night_lights', state: 'ready', factId: fact.fact_id },
    ]);
    expect(createRegistry(answer.input).resolve(fact.fact_id).status).toBe(
      'ready',
    );
    expect(fetch.mock.calls.map(([path]) => path)).toContain(
      '/api/facts/' + fact.fact_id + '/lineage',
    );
  });
  it.each(['status', 'extra-key', 'foreign-events'])(
    'refuses a planted start %s',
    async (plant) => {
      const { reply } = transport();
      if (plant === 'status') reply.startStatus = 200;
      if (plant === 'extra-key')
        Object.assign(reply.started, { extra: 'INVENTED' });
      if (plant === 'foreign-events')
        reply.started.events_url = '/api/answers/def-abc/events';
      await expect(
        runPublicStory('INVENTED-activity', 'en', selected),
      ).rejects.toThrow('story_refused');
    },
  );
  it.each(['provenance', 'input-classes'])(
    'refuses non-Public %s even in evidence without a displayed card',
    async (plant) => {
      const { reply, fact } = transport();
      const nonPublic: Fact = {
        ...fact,
        ...(plant === 'provenance'
          ? { provenance: 'synthetic' }
          : { input_classes: ['public', 'synthetic'] }),
      };
      reply.items.unshift({
        kind: 'evidence',
        data: { kind: 'utility_momentum', facts: [nonPublic] },
      });
      await expect(
        runPublicStory('INVENTED-activity', 'en', selected),
      ).rejects.toThrow('story_refused');
    },
  );
  it.each(['replacement', 'addition', 'omission'])(
    'refuses a chain-valid tool fact-set %s outside the accounted identities',
    async (plant) => {
      const { input, reply, fact } = transport();
      const other = {
        ...input.facts[0]!,
        fact: { ...fact, fact_id: factId(3) },
      };
      input.facts.push(other);
      reply.toolFacts =
        plant === 'replacement'
          ? [other.fact]
          : plant === 'addition'
            ? [fact, other.fact]
            : [];
      const checked = createRegistry(await loadRegistryInput(reply.toolFacts));
      for (const emitted of reply.toolFacts)
        expect(checked.resolve(emitted.fact_id).status).toBe('ready');
      await expect(
        runPublicStory('INVENTED-activity', 'en', selected),
      ).rejects.toThrow('story_refused');
    },
  );
  it('refuses a chain-valid story card of the wrong metric before returning cards', async () => {
    const { input } = transport();
    input.facts[0]!.metricKey = 'population_grid_people';
    await expect(
      runPublicStory('INVENTED-activity', 'en', selected),
    ).rejects.toThrow('story_refused');
  });
  it('loads a valid busyness observation with its row citation', async () => {
    transport();
    const result = await loadBusyness('INVENTED-venue');
    expect(result.cards).toEqual([
      {
        family: 'venue_busyness',
        state: 'ready',
        factId: factId(1),
        retrievedOn: '2026-01-01',
        providerUpdatedOn: null,
        day: 'monday',
        hour: '9',
      },
    ]);
  });
  it('refuses a busyness entry bound to a chain-valid night-lights fact', async () => {
    const { reply, fact } = transport();
    reply.entries[0]!.fact_id = fact.fact_id;
    await expect(loadBusyness('INVENTED-venue')).rejects.toThrow(
      'card_refused',
    );
  });
});

describe('listed place namespace', () => {
  it.each([
    ['public', 'place:INVENTED-venue-a', 'INVENTED-venue-a'],
    ['public', 'zone:INVENTED-a', null],
    ['national', 'place:INVENTED-venue-a', null],
    ['public', 'place:../x', null],
  ] as const)(
    'accepts only a public place key: %s / %s',
    (kind, public_code, expected) => {
      const input = completeInput();
      input.facts[0]!.metricKey = 'place_listing';
      input.facts[0]!.fact.geography = { kind, public_code };
      const feature: LayerFeature = {
        feature_id: 'INVENTED-feature',
        geometry_kind: 'point',
        metric_key: 'place_listing',
        provenance: 'public',
        subject: 'place',
        fact_id: input.facts[0]!.fact.fact_id,
      };
      expect(listedPlaceKey(feature, createRegistry(input))).toBe(expected);
    },
  );
});
