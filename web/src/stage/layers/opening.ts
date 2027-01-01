import { useCallback, useEffect, useMemo, useReducer, useState } from 'react';
import { loadPublicLayer } from '../../api/public-layer';
import {
  inputRelease,
  mergeInputs,
  registryForDisplay,
} from '../../api/public-opening';
import { acceptPayload } from './refuse';
import type { LayerPayload } from './payload';
import { withPublishedName } from './published-name';

const keys = ['health_centres', 'rail_plan'] as const;
type Key = (typeof keys)[number];
type Loaded = Awaited<ReturnType<typeof loadPublicLayer>>;
type Empty = { status: 'NO_DATA'; input: Loaded['input'] };
type Results = Partial<Record<Key, Loaded | Empty | null>>;

function openingView(results: Results) {
  const loaded = keys.flatMap((key) => {
    const result = results[key];
    if (!result || result.status === 'NO_DATA') return [];
    const row = result.payload.layers.find(
      (layer) => layer.visible && layer.key === key,
    );
    return row ? [{ result, row }] : [];
  });
  const inputs = loaded.map(({ result }) => result.input);
  for (const key of keys) {
    const result = results[key];
    if (result?.status === 'NO_DATA') inputs.push(result.input);
  }
  const { registry, refused, changed } = registryForDisplay(inputs);
  if (refused) loaded.length = 0;
  const sources = new Map(
    loaded.flatMap(({ result }) =>
      result.payload.sources.map(
        (source) => [source.sourceId, source] as const,
      ),
    ),
  );
  const payload: LayerPayload = {
    layers: loaded.map(({ row }) => row),
    sources: [...sources.values()],
    gazetteer_points: [],
  };
  const accepted = acceptPayload(payload, registry);
  const layers = accepted.ok ? accepted.draw.layers : [];
  const points = layers.flatMap((layer) =>
    layer.features.flatMap((feature) => {
      if (feature.geometry_kind !== 'point' || !feature.position) return [];
      const named = withPublishedName(layer.key, feature);
      if (!named.name_segments?.length && !named.name_ar?.length) return [];
      const source =
        layer.sources.find((s) => s.sourceId === feature.source_id) ??
        layer.sources[0];
      return source
        ? [
            {
              key: layer.key,
              feature: named,
              position: feature.position,
              source,
              factId: feature.fact_id ?? layer.sourceChainFactId,
            },
          ]
        : [];
    }),
  );
  return {
    changed,
    /** The release of these layers; null while none is read, or two differ. */
    release: changed ? null : (inputs.map(inputRelease).find(Boolean) ?? null),
    loading: keys.some((key) => results[key] === undefined),
    missing: keys.filter(
      (key) =>
        !changed &&
        results[key] !== undefined &&
        !points.some((point) => point.key === key),
    ),
    points,
    registry,
  };
}

export type OpeningPoint = ReturnType<typeof openingView>['points'][number];
type Preview = { id: string; press: () => void };
export type OpeningView = ReturnType<typeof openingView> & {
  revision: number;
  selected: OpeningPoint | undefined;
  select: (id: string | null) => void;
  preview?: OpeningPoint;
  pressPreview?: () => void;
  showPreview?: (preview: Preview) => void;
  stopPreview?: () => void;
};

export function useOpeningLayers(active: boolean) {
  // Pressing even the same result again must move the camera and focus its card.
  const [{ id, revision }, select] = useReducer(
    (previous: { id: string | null; revision: number }, id: string | null) => ({
      id,
      revision: previous.revision + 1,
    }),
    { id: null, revision: 0 },
  );
  const [highlight, showPreview] = useState<Preview | null>(null);
  const stopPreview = useCallback(() => showPreview(null), []);
  const [results, setResults] = useState<Results>({});
  useEffect(() => {
    if (!active) return;
    let current = true;
    // Defer until the mount survives the development StrictMode probe.
    queueMicrotask(() => {
      if (!current) return;
      for (const key of keys) {
        void loadPublicLayer(key)
          .then((result) => {
            // An empty layer has no source-chain anchor. Keep its identity only.
            if (result.status === 'NO_DATA') {
              const releaseId = inputRelease(result.input);
              const releases = releaseId ? [{ releaseId }] : [];
              return {
                status: result.status,
                input: { ...mergeInputs([]), releases },
              } as const;
            }
            return acceptPayload(result.payload, result.registry).ok
              ? result
              : null;
          })
          .catch(() => null)
          .then((result) => {
            if (current)
              setResults((previous) => ({ ...previous, [key]: result }));
          });
      }
    });
    return () => {
      current = false;
      select(null);
      setResults({});
    };
  }, [active]);
  const search = useMemo(() => openingView(results), [results]);
  if (!active) return;
  // Re-resolve the selection against the same checked rows as the search.
  // A late conflict between releases withdraws the place and its credit together.
  const selected =
    id === null
      ? undefined
      : search.points.find((point) => point.feature.feature_id === id);
  // Never draw a preview whose checked point has disappeared.
  const preview =
    highlight &&
    search.points.find((point) => point.feature.feature_id === highlight.id);
  return {
    ...search,
    selected,
    select,
    revision,
    preview: preview ?? undefined,
    pressPreview: highlight?.press,
    showPreview,
    stopPreview,
  };
}
