import { useEffect, useMemo, useState } from 'react';
import { loadPublicLayer } from '../../api/public-layer';
import {
  inputRelease,
  mergeInputs,
  registryForDisplay,
} from '../../api/public-opening';
import { acceptPayload } from './refuse';
import type { LayerFeature, LayerPayload } from './payload';
import { withPublishedName } from './published-name';

const keys = ['health_centres', 'rail_plan'] as const;
type Key = (typeof keys)[number];
type Loaded = Awaited<ReturnType<typeof loadPublicLayer>>;
type Empty = { status: 'NO_DATA'; input: Loaded['input'] };
type Results = Partial<Record<Key, Loaded | Empty | null>>;

function drawable(feature: LayerFeature) {
  return (
    (feature.geometry_kind === 'point' && feature.position) ||
    (feature.geometry_kind === 'line' && feature.path)
  );
}

function openingView(results: Results, revision: number) {
  const loaded = keys.flatMap((key) => {
    const result = results[key];
    if (!result || result.status === 'NO_DATA') return [];
    const row = result.payload.layers.find(
      (layer) => layer.visible && layer.key === key,
    );
    const features = row?.features.filter(drawable);
    if (!row || !features?.length) return [];
    return [{ key, result, row: { ...row, features } }];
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
      const source =
        layer.sources.find((s) => s.sourceId === feature.source_id) ??
        layer.sources[0];
      return feature.geometry_kind === 'point' && feature.position && source
        ? [
            {
              key: layer.key,
              // The marks, their cards and the search read this one row.
              feature: withPublishedName(layer.key, feature),
              position: feature.position,
              source,
              factId: feature.fact_id ?? layer.sourceChainFactId,
            },
          ]
        : [];
    }),
  );
  return {
    revision,
    changed,
    loading: keys.some((key) => results[key] === undefined),
    missing: keys.filter(
      (key) =>
        !changed &&
        results[key] !== undefined &&
        !layers.some((layer) => layer.key === key),
    ),
    sources: [...new Set(layers.flatMap((layer) => layer.sources))],
    layers,
    points,
    registry,
    payload: layers.length ? payload : null,
  };
}

export type OpeningView = ReturnType<typeof openingView>;
export type OpeningPoint = OpeningView['points'][number];

export function useOpeningLayers(active: boolean, revision: number) {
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
      setResults({});
    };
  }, [active]);
  return useMemo(
    () => (active ? openingView(results, revision) : undefined),
    [active, results, revision],
  );
}
