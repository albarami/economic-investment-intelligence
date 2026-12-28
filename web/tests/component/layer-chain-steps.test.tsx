// @vitest-environment jsdom
import { cleanup, fireEvent, render, within } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';

import { text, type Language } from '../../src/i18n';
import { PublicLayers } from '../../src/stage/layers/PublicLayers';
import {
  creditSources,
  layerRegistry,
  layerSourceRow,
} from '../fixtures/layer-registry';
import { basePayload, CHAIN_ID } from '../fixtures/layers';
import { numeralsOutsideChips } from '../fixtures/numerals';

afterEach(cleanup);

const sources = creditSources('src_places', 'src_index');

// Descending fact IDs distinguish link order from a sort by ID.
function factIds(count: number) {
  return Array.from(
    { length: count },
    (_, i) => CHAIN_ID.slice(0, -2) + (255 - i).toString(16),
  );
}

function layer(count: number) {
  const ids = factIds(count);
  const payload = basePayload({ sources: sources.map(layerSourceRow) });
  const places = payload.layers[0]!;
  places.source_chain_fact_id = ids[0]!;
  places.features = ids.map((id, index) => ({
    ...places.features[0]!,
    feature_id: `sample_${id}`,
    name_segments: [
      {
        kind: 'plain',
        text: `Sample place ${String.fromCodePoint(0x4e00 + index)}`,
      },
    ],
    fact_id: id,
  }));
  const registry = layerRegistry(
    ids.map((id) => ({
      id,
      metric: 'place_listing',
      table: 'pub_place',
      sources: id === ids.at(-1) ? sources : [sources[0]!],
    })),
  );
  return { payload, registry };
}

function show(count: number, language: Language = 'en') {
  const opened: string[] = [];
  const view = (size: number) => (
    <PublicLayers
      {...layer(size)}
      language={language}
      onOpenChain={(id) => opened.push(id)}
    />
  );
  const { container, rerender } = render(view(count));
  const chain = container.querySelector<HTMLElement>(
    '[data-part="layer-chain"]',
  )!;
  const toggle = chain.querySelector<HTMLButtonElement>(
    '[data-scope="layer"]',
  )!;
  const links = () => [...chain.querySelectorAll('[data-scope="lineage"]')];
  const records = () =>
    links().map((link) =>
      link.querySelector('[data-record]')?.getAttribute('data-record'),
    );
  const group = () =>
    within(chain).queryByRole('group', {
      name: text(language, 'layers.name.public_places'),
    });
  function control(key: 'guided.back' | 'guided.next') {
    const buttons = group();
    return (
      buttons &&
      within(buttons).queryByRole('button', { name: text(language, key) })
    );
  }
  return {
    chain,
    toggle,
    links,
    records,
    opened,
    group,
    back: () => control('guided.back'),
    next: () => control('guided.next'),
    resize: (size: number) => rerender(view(size)),
  };
}

describe.each(['en', 'ar'] as const)('layer chain in %s', (language) => {
  it('L1 keeps all credits but no lineage buttons while closed', () => {
    const { chain, toggle, links } = show(120, language);
    for (const [index, open] of [false, true, false].entries()) {
      if (index) fireEvent.click(toggle);
      const action = text(
        language,
        open ? 'drawer.close' : 'layers.chain.action',
      );
      expect(toggle.textContent).toBe(
        `${action} · ${text(language, 'layers.name.public_places')}`,
      );
      expect(toggle.getAttribute('aria-expanded')).toBe(String(open));
      const list = document.getElementById(
        toggle.getAttribute('aria-controls')!,
      );
      expect(list?.hidden).toBe(!open);
      const credits = chain.querySelectorAll(
        '[data-component="source_credit"]',
      );
      expect(
        [...credits].map((credit) => {
          const chip = credit.querySelector('[data-record]');
          return [chip?.getAttribute('data-record'), chip?.textContent];
        }),
      ).toEqual(sources.map((s) => [s.sourceId, s.publisher]));
      if (!open) {
        expect(links()).toHaveLength(0);
        expect(chain.querySelector('[role="group"]')).toBeNull();
      }
    }
  });

  it('L2 opens every fact once in link order across three steps', () => {
    const { toggle, chain, links, opened, next, group } = show(120, language);
    fireEvent.click(toggle);
    for (const size of [50, 50, 20]) {
      if (opened.length) fireEvent.click(next()!);
      const buttons = links();
      expect(buttons).toHaveLength(size);
      expect(new Set(buttons.map((button) => button.textContent)).size).toBe(
        size,
      );
      expect(buttons.every((button) => !button.closest('[hidden]'))).toBe(true);
      expect(numeralsOutsideChips(chain)).toEqual([]);
      for (const button of buttons) fireEvent.click(button);
    }
    expect(opened).toEqual(factIds(120));
    expect(
      [...group()!.querySelectorAll('button')].map((b) => b.textContent),
    ).toEqual([text(language, 'guided.back'), text(language, 'guided.next')]);
    expect(group()!.closest('[dir]')?.getAttribute('dir')).toBe(
      language === 'ar' ? 'rtl' : 'ltr',
    );
  });

  it('L3 keeps focus and the same links when pressed at either end', () => {
    const { toggle, records, back, next, resize } = show(120, language);
    fireEvent.click(toggle);
    const first = records();
    expect(back()?.getAttribute('aria-disabled')).toBe('true');
    fireEvent.click(next()!);
    expect(records()).not.toEqual(first);
    const previous = back()!;
    previous.focus();
    fireEvent.click(previous);
    expect(document.activeElement).toBe(previous);
    expect(previous.getAttribute('aria-disabled')).toBe('true');
    expect(previous.matches(':disabled')).toBe(false);
    expect(records()).toEqual(first);
    fireEvent.click(previous);
    expect(document.activeElement).toBe(previous);
    expect(records()).toEqual(first);
    const forward = next()!;
    forward.focus();
    fireEvent.click(forward);
    fireEvent.click(forward);
    expect(document.activeElement).toBe(forward);
    expect(forward.getAttribute('aria-disabled')).toBe('true');
    expect(forward.matches(':disabled')).toBe(false);
    const last = records();
    expect(last).toHaveLength(20);
    fireEvent.click(forward);
    expect(document.activeElement).toBe(forward);
    expect(records()).toEqual(last);
    resize(160);
    expect(records().slice(0, 20)).toEqual(last);
  });
});

it('L4 starts at the first fifty after closing on the third step', () => {
  const { toggle, next, records } = show(120);
  fireEvent.click(toggle);
  const first = records();
  expect(first).toHaveLength(50);
  expect(next()).not.toBeNull();
  fireEvent.click(next()!);
  fireEvent.click(next()!);
  expect(records()).toHaveLength(20);
  fireEvent.click(toggle);
  fireEvent.click(toggle);
  expect(records()).toEqual(first);
});

it('L5 shows the last ten when the open layer shrinks to sixty', () => {
  const { toggle, next, back, resize, links, opened } = show(120);
  fireEvent.click(toggle);
  expect(next()).not.toBeNull();
  fireEvent.click(next()!);
  fireEvent.click(next()!);
  expect(links()).toHaveLength(20);
  resize(60);
  expect(links()).toHaveLength(10);
  for (const button of links()) fireEvent.click(button);
  expect(opened).toEqual(factIds(60).slice(50));
  expect(next()?.getAttribute('aria-disabled')).toBe('true');
  fireEvent.click(back()!);
  expect(links()).toHaveLength(50);
});

it('L6 adds both controls only above fifty lineages', () => {
  const { toggle, chain, links, resize, back, next } = show(50);
  fireEvent.click(toggle);
  expect(links()).toHaveLength(50);
  expect(chain.querySelectorAll('button')).toHaveLength(51);
  expect(back()).toBeNull();
  expect(next()).toBeNull();
  resize(51);
  expect(back()).not.toBeNull();
  expect(next()).not.toBeNull();
  expect(links()).toHaveLength(50);
  fireEvent.click(next()!);
  expect(links()).toHaveLength(1);
});

it('L7 shows two links together and opens a single fact directly', () => {
  const { toggle, links, opened, resize, group } = show(2);
  fireEvent.click(toggle);
  expect(group()).toBeNull();
  expect(links()).toHaveLength(2);
  for (const button of links()) fireEvent.click(button);
  expect(opened).toEqual(factIds(2));
  resize(1);
  expect(toggle.hasAttribute('aria-expanded')).toBe(false);
  expect(toggle.hasAttribute('aria-controls')).toBe(false);
  fireEvent.click(toggle);
  expect(links()).toHaveLength(0);
  expect(opened).toEqual([...factIds(2), ...factIds(1)]);
});
