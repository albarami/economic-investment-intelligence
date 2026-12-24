/** The route orders the series, uses or unit types, and periods. */
import { useSyncExternalStore } from 'react';
import type { LayerFeature } from './payload';
import type { DrawnLayer } from './refuse';

type SaleChoice = {
  series?: LayerFeature['series'];
  use?: string;
  period?: string;
};
/** The use shown before the visitor chooses one, when the release holds it. */
const FIRST_USE = 'residential';
let choice: SaleChoice = {};
const listeners = new Set<() => void>();

export function chooseSale(next: SaleChoice): void {
  choice = next;
  listeners.forEach((listener) => listener());
}

export function subscribeSales(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

function readChoice() {
  return choice;
}

export function useSaleChoice() {
  return useSyncExternalStore(subscribeSales, readChoice, readChoice);
}

export function saleView(layers: DrawnLayer[], selected = choice) {
  const sales = layers.find((layer) => layer.key === 'property_prices');
  const features = sales?.features ?? [];
  const seriesKeys = [...new Set(features.map((feature) => feature.series!))];
  const series =
    seriesKeys.find((key) => key === selected.series) ?? seriesKeys[0];
  const current = series === selected.series ? selected : {};
  const rows = features.filter((feature) => feature.series === series);
  const uses = [...new Set(rows.map((feature) => feature.class_group!))];
  const use =
    uses.find((key) => key === current.use) ??
    uses.find((key) => key === FIRST_USE) ??
    uses[0];
  const matches = rows.filter((feature) => feature.class_group === use);
  const monthly = series === 'residential_unit_sales';
  const field = monthly ? 'month' : 'year';
  const periods = [...new Set(matches.map((feature) => feature[field]!))];
  const period = periods.find((key) => key === current.period) ?? periods[0];
  const shown = matches.filter((feature) => feature[field] === period);
  const first = shown[0];
  return {
    seriesKeys,
    series,
    monthly,
    uses,
    use,
    periods,
    period,
    layers: layers.map((layer) =>
      layer === sales
        ? {
            ...layer,
            features: shown,
            sourceIds: first?.source_id ? [first.source_id] : layer.sourceIds,
            sourceChainFactId: first?.fact_id ?? layer.sourceChainFactId,
          }
        : layer,
    ),
  };
}
