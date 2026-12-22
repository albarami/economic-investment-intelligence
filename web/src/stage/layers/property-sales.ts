/** Sales use and year are source keys. The route supplies their display order. */
import { useSyncExternalStore } from 'react';
import type { DrawnLayer } from './refuse';

type SaleChoice = { use?: string; year?: string };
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
  const uses = [...new Set(features.map((feature) => feature.class_group!))];
  const use = uses.find((key) => key === selected.use) ?? uses[0];
  const matches = features.filter((feature) => feature.class_group === use);
  const years = [...new Set(matches.map((feature) => feature.year!))];
  const year = years.find((key) => key === selected.year) ?? years[0];
  const shown = matches.filter((feature) => feature.year === year);
  return {
    uses,
    use,
    years,
    year,
    layers: sales
      ? layers.map((layer) =>
          layer === sales ? { ...layer, features: shown } : layer,
        )
      : layers,
  };
}
