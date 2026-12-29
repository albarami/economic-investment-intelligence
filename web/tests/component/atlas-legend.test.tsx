// @vitest-environment jsdom
import { readFileSync } from 'node:fs';
import { cleanup, fireEvent, within } from '@testing-library/react';
import { afterEach, describe, expect, it, onTestFinished, vi } from 'vitest';
import { text } from '../../src/i18n';
import { numeralsOutsideChips } from '../fixtures/numerals';
import { fixture, mountedStage } from '../unit/drawn-stage';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe.each(['en', 'ar'] as const)('compact map key in %s', (language) => {
  it('keeps the year and scale visible beside one disclosure for both actions', async () => {
    const view = await mountedStage(language);
    const key = view.plate()!;
    const layer = view.props.layerPayload!.layers[0]!;
    const more = key.querySelector<HTMLDetailsElement>('details.legend-more');
    expect(more).not.toBeNull();
    expect(more!.open).toBe(false);
    const summary = more!.querySelector('summary')!;
    expect(summary.textContent).toBe(text(language, 'atlas.legend.more'));
    expect(key.querySelector(':scope > strong')?.textContent).toBe(
      text(language, 'layers.hero.name'),
    );
    expect(
      key.querySelector(':scope > [data-fact-chip="reference"]')?.textContent,
    ).toBe('2025');
    expect(
      key.querySelectorAll(':scope > [data-part="class-legend"] li'),
    ).toHaveLength(5);
    fireEvent.click(summary);
    expect(more!.open).toBe(true);
    const actions = within(more!);
    fireEvent.click(
      actions.getByRole('button', { name: text(language, 'layers.fc.method') }),
    );
    expect(view.chain).toHaveBeenCalledWith(
      layer.source_chain_fact_id,
      undefined,
      'zone_electricity_growth',
    );
    fireEvent.click(
      actions.getByRole('button', { name: text(language, 'layers.fc.table') }),
    );
    expect(
      actions.getByRole('table').querySelectorAll('tbody tr'),
    ).toHaveLength(layer.features.length + layer.not_ranked!.length);
    fireEvent.click(summary);
    expect(more!.open).toBe(false);
  });

  it('names each class with its actual bound and keeps its own source on Enter', async () => {
    vi.stubGlobal('innerWidth', 1920);
    vi.stubGlobal('innerHeight', 1080);
    const view = await mountedStage(language);
    const key = view.plate()!;
    const layer = view.props.layerPayload!.layers[0]!;
    const bands = key.querySelectorAll('li[data-class]');
    expect(bands).toHaveLength(5);
    for (const [i, band] of [...bands].entries()) {
      const item = layer.class_breaks![0]!.breaks[i]!;
      const swatch = band.querySelector('[data-swatch]')!;
      expect(swatch.getAttribute('aria-hidden')).toBe('true');
      expect(swatch.getAttribute('data-swatch')).toBe(item.class_id);
      expect(swatch.getAttribute('title')).toBe(
        text(language, `layers.night.class.${item.class_id}`),
      );
      const labels = band.getAttribute('aria-labelledby')?.split(' ') ?? [];
      expect(
        labels.map((id) => document.getElementById(id)?.textContent),
      ).toEqual([
        text(language, `layers.night.class.${item.class_id}`),
        text(language, 'layers.class.upTo'),
      ]);
      const chip = band.querySelector('button[data-fact-id]')!;
      expect(chip.getAttribute('data-fact-id')).toBe(item.fact_id);
      fireEvent.keyDown(chip, { key: 'Enter' });
      expect(view.chain).toHaveBeenLastCalledWith(item.fact_id);
    }
    expect(numeralsOutsideChips(key)).toEqual([]);
  });

  it('uses plain figures in the scale and keeps the chip boxes in the table', async () => {
    const view = await mountedStage(language);
    view.container.classList.add('atlas');
    const style = document.createElement('style');
    // jsdom can't resolve a border set via a theme variable. Use contrasting
    // colours to check that the scale alone loses its box.
    style.textContent = readFileSync('src/atlas/panels.css', 'utf8')
      .replaceAll('var(--atlas-line)', 'red')
      .replaceAll('var(--atlas-field)', 'blue');
    document.head.append(style);
    onTestFinished(() => style.remove());
    const key = view.plate()!;
    const figures = key.querySelectorAll(
      ':scope > [data-fact-chip="reference"], li[data-class] [data-fact-chip="compact"]',
    );
    expect(figures).toHaveLength(6);
    const transparent = 'rgba(0, 0, 0, 0)';
    for (const figure of figures) {
      const computed = getComputedStyle(figure);
      expect(computed.borderColor).toBe(transparent);
      expect(computed.backgroundColor).toBe(transparent);
      expect(computed.padding).toBe('0px');
    }
    fireEvent.click(key.querySelector('.legend-more > summary')!);
    fireEvent.click(
      within(key).getByRole('button', {
        name: text(language, 'layers.fc.table'),
      }),
    );
    const table = getComputedStyle(key.querySelector('table button.chip')!);
    expect(table.borderColor).toBe('rgb(255, 0, 0)');
    expect(table.backgroundColor).toBe('rgb(0, 0, 255)');
  });

  it('retires each missing class when its final excluded area leaves', async () => {
    const view = await mountedStage(language);
    for (const count of [3, 1, 0]) {
      const scene = fixture('zone_electricity_growth');
      const layer = scene.layerPayload.layers[0]!;
      layer.not_ranked = layer.not_ranked!.slice(0, count);
      await view.change(scene);
      const visible = view.plate()!.querySelectorAll('[data-excluded]');
      expect(
        [...visible].map((item) => item.getAttribute('data-excluded')),
      ).toEqual(layer.not_ranked.map((area) => area.reason_key));
    }
  });
});
