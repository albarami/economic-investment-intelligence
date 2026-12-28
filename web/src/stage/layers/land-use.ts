/** One selected category, shared by the map and plate. No numeric facts. */
import { useSyncExternalStore } from 'react';
import type { DrawnLayer } from './refuse';
import type { NotRankedZone } from './payload';

export function guideState(layer: DrawnLayer, zone: NotRankedZone) {
  return zone.use_states?.find(
    (s) => s.use_category === layer.classBreaks[0]?.group_key,
  );
}

export function hasGuideRanges(layer: DrawnLayer) {
  return (
    layer.key === 'land_prices' &&
    layer.notRanked.some(
      (zone) => guideState(layer, zone)?.reason_key === 'range_published',
    )
  );
}

export type UseChoice = { kind: 'initial' } | { kind: 'chosen'; key: string };
let choice: UseChoice = { kind: 'initial' };
const listeners = new Set<() => void>();
export function readUseChoice(): UseChoice {
  return choice;
}
export function chooseUse(key: string): void {
  choice = { kind: 'chosen', key };
  listeners.forEach((listener) => listener());
}
export function resetUseChoice(): void {
  choice = { kind: 'initial' };
  listeners.forEach((listener) => listener());
}
export function subscribeUseChoice(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}
export function useLandUse(): UseChoice {
  return useSyncExternalStore(subscribeUseChoice, readUseChoice, readUseChoice);
}
export function landGroupKeys(layers: readonly DrawnLayer[]): string[] {
  return (
    layers
      .find((layer) => layer.key === 'land_prices')
      ?.classBreaks.flatMap((group) =>
        group.group_key === null ? [] : [group.group_key],
      ) ?? []
  );
}
export function activeUse(
  groups: readonly string[],
  selected: UseChoice,
): string | null {
  // A shop request cannot fall through to the first (often residential) class.
  if (selected.kind === 'chosen' && selected.key === 'CommercialPrices')
    return groups.includes(selected.key) ? selected.key : null;
  return selected.kind === 'chosen' && groups.includes(selected.key)
    ? selected.key
    : (groups[0] ?? null);
}
export function forUse(
  layers: readonly DrawnLayer[],
  active: string | null,
): DrawnLayer[] {
  return layers.map((layer) =>
    layer.key === 'land_prices'
      ? {
          ...layer,
          features: layer.features.filter(
            (feature) => feature.class_group === active,
          ),
          guideOutlines: layer.notRanked,
          notRanked: layer.notRanked.filter((zone) =>
            zone.use_states?.some((state) => state.use_category === active),
          ),
          classBreaks: layer.classBreaks.filter(
            (group) => group.group_key === active,
          ),
        }
      : layer,
  );
}
