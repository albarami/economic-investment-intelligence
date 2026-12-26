/**
 * The mounted opening with an invented map, two invented searchable lists
 * and the invented service of a pressed place, for the tests of the card.
 * A test file names the three mocks itself; their factories are here.
 */
import { act, fireEvent, render } from '@testing-library/react';
import { vi } from 'vitest';

import { MountedPublicShell } from '../../src/app/MountedPublicShell';
import { createRegistry } from '../../src/facts/registry';
import type { PartTable } from '../../src/journeys/answer/parts';
import { SINGLE_PRESS_MS } from '../../src/journeys/press/ground';
import type {
  LayerFeature,
  LayerPayload,
} from '../../src/stage/layers/payload';
import {
  completeInput,
  factId,
  makeBinding,
  makeFact,
  makeLineage,
  makeSource,
} from './facts';
import { layerSourceRow } from './layer-registry';
import { plain } from './layers';
import { lists, map } from './pressed-map';
import { MARK_SPOT, placeService, RELEASE } from './pressed-place';

export const MARK_NAME = 'INVENTED-Zuhra';
export const MARK_NAME_AR = 'مركز زهرة المخترع';

/** One named point of a searchable list; the health centre is the mark. */
function listAnswer(key: string) {
  const rail = key === 'rail_plan';
  const tableName = rail ? 'pub_rail_plan' : 'pub_health_centre';
  const metricKey = rail ? 'rail_feature' : 'health_centre_name';
  const lineageId = `lin_${key}`;
  const id = factId(rail ? 1 : 0);
  const source = makeSource({
    sourceId: key,
    datasetOrPage: `INVENTED-list ${key}`,
  });
  const input = {
    ...completeInput(),
    facts: [
      makeBinding({
        metricKey,
        fact: makeFact({ fact_id: id, lineage_ref: lineageId }),
      }),
    ],
    tables: [{ releaseId: RELEASE, tableName }],
    lineages: [makeLineage({ lineageId, tableName, sourceIds: [key] })],
    sources: [source],
  };
  const feature: LayerFeature = {
    feature_id: key,
    metric_key: metricKey,
    subject: 'place',
    provenance: 'public',
    geometry_kind: 'point',
    position: rail ? [0.9, 0.9] : [MARK_SPOT.longitude, MARK_SPOT.latitude],
    fact_id: id,
    name_segments: [plain(rail ? 'INVENTED-Halt' : MARK_NAME)],
    name_ar: [plain(rail ? 'موقف مخترع' : MARK_NAME_AR)],
    ...(rail ? { status_key: 'planned' } : {}),
  };
  const payload: LayerPayload = {
    layers: [
      {
        key,
        visible: true,
        features: [feature],
        source_chain_fact_id: id,
        source_id: key,
      },
    ],
    sources: [layerSourceRow(source)],
    gazetteer_points: [],
  };
  return { status: 'ok', payload, input, registry: createRegistry(input) };
}

lists.answer = listAnswer;

/** Lets the promises that are ready run; the test holds the clock. */
export async function flush(ms = 20): Promise<void> {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

export type Service = ReturnType<typeof placeService>;

/** The page on its opening, with the service behind the page's own fetch. */
export async function mountPage(
  options: {
    language?: 'en' | 'ar';
    service?: Service;
    table?: PartTable;
  } = {},
) {
  const service = options.service ?? placeService();
  vi.stubGlobal('fetch', (path: string, init?: { body?: string }) =>
    path.startsWith('/api/tools/')
      ? service.fetchLike(path, init as { body: string })
      : service.chainFetch(path),
  );
  history.replaceState(null, '', `/?lang=${options.language ?? 'en'}`);
  const view = render(
    <MountedPublicShell
      extractUrl="/INVENTED.pmtiles"
      {...(options.table ? { answerParts: options.table } : {})}
    />,
  );
  await act(async () => {
    await import('../../src/stage/map-boot');
    await import('../../src/stage/layers/overlay');
  });
  await flush();
  return { root: view.container, service };
}

/** One press on the ground of the map, at a pixel, and the wait after it. */
export async function pressGround(x: number, y: number): Promise<void> {
  await act(async () => {
    map.emit('click', { x, y });
    await vi.advanceTimersByTimeAsync(SINGLE_PRESS_MS);
  });
  await flush();
}

export function card(root: ParentNode): HTMLElement | null {
  return root.querySelector<HTMLElement>('[data-part="place-card"]');
}

export function slotOf(root: ParentNode, key: string): HTMLElement | null {
  return root.querySelector<HTMLElement>(
    `[data-part="place-card"] [data-slot="${key}"]`,
  );
}

export async function press(node: Element | null | undefined): Promise<void> {
  if (!node) throw new Error('nothing to press');
  await act(async () => {
    fireEvent.click(node);
  });
  await flush();
}
