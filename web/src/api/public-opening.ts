/** S3 opening/story transport. Only returned facts and closed user choices cross. */
import { catalogue } from '../brief/catalogue';
import {
  contextAccepted,
  type ContextPayload,
} from '../cards/PublicContextCard';
import {
  createRegistry,
  type FactRegistry,
  type RegistryInput,
} from '../facts/registry';
import type { Fact } from '../facts/types';
import type { Language } from '../i18n';
import type { LayerFeature } from '../stage/layers/payload';
import type { PinBody, PlaceBody, ShapeIdBody } from '../controls/area-request';
import { createSameOriginFetch, postMakeArea, postShape } from './areas';
import { loadRegistryInput } from './release';

export type SelectedArea = PinBody | PlaceBody | ShapeIdBody;
export type StorySelection =
  | { shape_id: string }
  | {
      pin: { lat: number; lon: number };
      mode: string;
      cutoff: number;
    };

/** Named keys are resolved on the server; persist its exact outline as a session shape. */
export async function storySelection(
  selected: SelectedArea,
): Promise<StorySelection> {
  if ('shape_id' in selected) return selected;
  if ('latitude' in selected)
    return {
      pin: { lat: selected.latitude, lon: selected.longitude },
      mode: selected.mode,
      cutoff: selected.cutoff,
    };
  const client = createSameOriginFetch();
  const answer = await postMakeArea(selected, client);
  if (
    answer.kind !== 'envelope' ||
    answer.envelope.status !== 'OK' ||
    !answer.envelope.payload
  )
    throw new Error('area_refused');
  if (answer.envelope.payload.outline.type === 'Circle') {
    const [lon, lat] = answer.envelope.payload.outline.coordinates;
    return { pin: { lat, lon }, mode: selected.mode, cutoff: selected.cutoff };
  }
  const registered = await postShape(
    {
      geometry: {
        type: 'Polygon',
        coordinates: answer.envelope.payload.outline.coordinates as readonly [
          readonly (readonly [number, number])[],
        ],
      },
    },
    client,
  );
  if (!registered.ok) throw new Error('area_refused');
  return { shape_id: registered.shapeId };
}

/** Merge chains, retaining the original fact binding shared by every view. */
export function mergeInputs(inputs: readonly RegistryInput[]): RegistryInput {
  if (
    new Set(
      inputs.flatMap((input) =>
        input.releases.map((release) => release.releaseId),
      ),
    ).size > 1
  )
    throw new Error('chain_conflict');
  function unique<T>(rows: readonly T[], key: (row: T) => string): T[] {
    const held = new Map<string, T>();
    for (const row of rows) {
      const previous = held.get(key(row));
      if (previous && JSON.stringify(previous) !== JSON.stringify(row))
        throw new Error('chain_conflict');
      if (!previous) held.set(key(row), row);
    }
    return [...held.values()];
  }
  return {
    facts: unique(
      inputs.flatMap((i) => i.facts),
      (r) => r.fact.fact_id,
    ),
    releases: unique(
      inputs.flatMap((i) => i.releases),
      (r) => r.releaseId,
    ),
    tables: unique(
      inputs.flatMap((i) => i.tables),
      (r) => r.releaseId + ':' + r.tableName,
    ),
    lineages: unique(
      inputs.flatMap((i) => i.lineages),
      (r) => r.lineageId + ':' + r.factId,
    ),
    sources: unique(
      inputs.flatMap((i) => i.sources),
      (r) => r.sourceId,
    ),
  };
}

export interface StoryEvidence {
  input: RegistryInput;
  cards: ContextPayload[];
  accountingPassed: true;
}

type Frame = { kind: string; data: Record<string, unknown> };
export function readStoryFrames(source: string): Frame[] {
  const frames: Frame[] = [];
  for (const block of source.replace(/\r\n/g, '\n').split('\n\n')) {
    if (!block.trim()) continue;
    const lines = block.split('\n');
    const kind = lines.find((line) => line.startsWith('event: '))?.slice(7);
    const raw = lines
      .filter((line) => line.startsWith('data: '))
      .map((line) => line.slice(6))
      .join('\n');
    if (!kind || !raw) throw new Error('story_refused');
    const data: unknown = JSON.parse(raw);
    if (
      ![
        'plan_step',
        'stage',
        'evidence',
        'receipt',
        'status',
        'narrative',
        'done',
        'error',
      ].includes(kind)
    )
      throw new Error('story_refused');
    if (kind === 'narrative') {
      frames.push({ kind, data: {} });
      continue;
    }
    if (!data || typeof data !== 'object' || Array.isArray(data))
      throw new Error('story_refused');
    frames.push({ kind, data: data as Record<string, unknown> });
  }
  // The structured brief is released only after all accounting checks, template
  // writer status, and the terminal event. Never render narrative text from SSE.
  const receipt = frames.findIndex((frame) => frame.kind === 'receipt');
  const checks = frames[receipt]?.data['Checked before display'];
  const names = [
    'Sources',
    'Assumptions',
    'Nothing invented',
    'Scope',
    'Limits stated',
  ];
  if (
    receipt < 0 ||
    !checks ||
    typeof checks !== 'object' ||
    names.some((name) => (checks as Record<string, unknown>)[name] !== true) ||
    JSON.stringify(frames[receipt]?.data.egress) !== '[]' ||
    !frames.some(
      (frame, index) =>
        index > receipt &&
        frame.kind === 'status' &&
        frame.data.writer === 'template',
    ) ||
    frames.at(-1)?.kind !== 'done' ||
    frames.some(
      (frame, index) =>
        frame.kind === 'error' ||
        (frame.kind === 'narrative' && index < receipt),
    )
  )
    throw new Error('story_refused');
  const brief = frames.at(-1)!.data.brief as
    Record<string, unknown> | undefined;
  if (
    !brief ||
    brief.catalogue_version !== catalogue.version ||
    brief.headline_key !== 'foundation_headline' ||
    brief.decision_template_key !== 'foundation_decision'
  )
    throw new Error('story_refused');
  return frames;
}

/** The events address of the closed playbook start body, or null. */
export function startedEventsUrl(
  started: Record<string, unknown>,
): string | null {
  const id = started.answer_id;
  if (
    Object.keys(started).sort().join() !== 'answer_id,events_url' ||
    typeof id !== 'string' ||
    !/^[a-f0-9-]+$/.test(id)
  )
    return null;
  const address = '/api/answers/' + id + '/events';
  return started.events_url === address ? address : null;
}

export async function runPublicStory(
  activity: string,
  lang: Language,
  selected: SelectedArea,
): Promise<StoryEvidence> {
  const selection = await storySelection(selected);
  const response = await fetch('/api/playbooks/site_check', {
    method: 'POST',
    credentials: 'same-origin',
    redirect: 'error',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ activity, lang, ...selection }),
  });
  if (response.status !== 202) throw new Error('story_refused');
  const started = (await response.json()) as Record<string, unknown>;
  const eventsUrl = startedEventsUrl(started);
  if (eventsUrl === null) throw new Error('story_refused');
  const stream = await fetch(eventsUrl, {
    credentials: 'same-origin',
    redirect: 'error',
  });
  if (!stream.ok) throw new Error('story_refused');
  const frames = readStoryFrames(await stream.text());
  const inputs: RegistryInput[] = [];
  const cards: ContextPayload[] = [];
  for (const frame of frames.filter((frame) => frame.kind === 'evidence')) {
    const wireFacts = frame.data.facts;
    if (
      !Array.isArray(wireFacts) ||
      wireFacts.some(
        (fact: Fact) =>
          fact.provenance !== 'public' ||
          JSON.stringify(fact.input_classes) !== '["public"]',
      )
    )
      throw new Error('story_refused');
    const family = frame.data.kind;
    if (family !== 'night_lights' && family !== 'population_age_sex') continue;
    const identities = frame.data.fact_ids;
    if (!Array.isArray(identities)) throw new Error('story_refused');
    if (!identities.length) {
      cards.push({ family, state: 'no_data', reason: 'missing_input' });
      continue;
    }
    const first = wireFacts[0] as Fact | undefined;
    if (!first || typeof frame.data.area_id !== 'string')
      throw new Error('story_refused');
    const args =
      family === 'night_lights'
        ? { area_id: frame.data.area_id, month_key: first.period }
        : { area_id: frame.data.area_id, split: 'none' };
    const response = await fetch('/api/tools/' + family, {
      method: 'POST',
      credentials: 'same-origin',
      redirect: 'error',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(args),
    });
    if (!response.ok) throw new Error('story_refused');
    const body = (await response.json()) as {
      tool: string;
      status: string;
      facts: Fact[];
    };
    if (
      body.tool !== family ||
      body.status !== 'OK' ||
      !Array.isArray(body.facts) ||
      JSON.stringify(body.facts.map((fact) => fact.fact_id).sort()) !==
        JSON.stringify([...identities].sort())
    )
      throw new Error('story_refused');
    const input = await loadRegistryInput(body.facts);
    inputs.push(input);
    const registry = createRegistry(input);
    for (const fact of body.facts) {
      const resolved = registry.resolve(fact.fact_id);
      if (resolved.status !== 'ready') throw new Error('story_refused');
      const payload: ContextPayload =
        family === 'night_lights'
          ? { family, state: 'ready', factId: fact.fact_id }
          : {
              family,
              state: 'ready',
              factId: fact.fact_id,
              ageBand:
                resolved.binding.qualifiers?.age_band === 'all'
                  ? null
                  : (resolved.binding.qualifiers?.age_band ?? null),
              sex: 'none',
            };
      if (!contextAccepted(payload, registry)) throw new Error('story_refused');
      cards.push(payload);
    }
  }
  const input = mergeInputs(inputs);
  return { input, cards, accountingPassed: true };
}

/** Card C37 is selected by returned place keys; never joined to a people estimate. */
export async function loadBusyness(
  placeKey: string,
): Promise<{ input: RegistryInput; cards: ContextPayload[] }> {
  const response = await fetch('/api/tools/venue_busyness', {
    method: 'POST',
    credentials: 'same-origin',
    redirect: 'error',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ place_keys: [placeKey] }),
  });
  if (!response.ok) throw new Error('card_refused');
  const body = (await response.json()) as {
    tool: string;
    status: string;
    facts: Fact[];
    payload: { entries: Record<string, unknown>[] } | null;
  };
  if (
    body.tool !== 'venue_busyness' ||
    !['OK', 'NO_DATA'].includes(body.status) ||
    !Array.isArray(body.facts)
  )
    throw new Error('card_refused');
  const input = await loadRegistryInput(body.facts);
  const registry = createRegistry(input);
  const cards: ContextPayload[] = [];
  for (const entry of body.payload?.entries ?? []) {
    if (entry.status !== 'OK') continue;
    const payload = {
      family: 'venue_busyness',
      state: 'ready',
      factId: entry.fact_id,
      retrievedOn: entry.retrieved_on,
      providerUpdatedOn: entry.provider_updated_on,
      day: entry.weekday,
      hour: entry.hour,
    };
    if (!contextAccepted(payload, registry)) throw new Error('card_refused');
    cards.push(payload);
  }
  if (!cards.length)
    cards.push({
      family: 'venue_busyness',
      state: 'no_data',
      reason: 'missing_input',
    });
  return { input, cards };
}

/** The named layer's Fact uses the documented `place:` public-code namespace.
 * No row key is inferred from a table name or a feature identifier. */
export function listedPlaceKey(
  feature: LayerFeature,
  registry: FactRegistry,
): string | null {
  if (!feature.fact_id || feature.metric_key !== 'place_listing') return null;
  const resolved = registry.resolve(feature.fact_id);
  if (
    resolved.status !== 'ready' ||
    resolved.binding.metricKey !== 'place_listing'
  )
    return null;
  const code = resolved.binding.fact.geography.public_code;
  if (
    resolved.binding.fact.geography.kind !== 'public' ||
    !code?.startsWith('place:')
  )
    return null;
  const key = code.slice('place:'.length);
  return /^[A-Za-z0-9][A-Za-z0-9-]*$/.test(key) ? key : null;
}
