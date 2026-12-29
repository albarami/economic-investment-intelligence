// @vitest-environment jsdom
import { readFileSync } from 'node:fs';
import { cleanup, fireEvent, within } from '@testing-library/react';
import { afterEach, expect, it, onTestFinished, vi } from 'vitest';

import { direction, text } from '../../src/i18n';
import { CARD_STYLES } from '../question_lab/styles';
import { mountedStage } from './drawn-stage';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it('keeps the painted scale, excluded zones, source and table outside the optional inspector', async () => {
  for (const language of ['en', 'ar'] as const) {
    const view = await mountedStage(language);
    const layer = view.props.layerPayload!.layers[0]!;
    const inspector =
      view.container.querySelector<HTMLDetailsElement>('.layer-inspector')!;
    expect(inspector.open).toBe(false);
    const plate = view.plate();
    expect(plate?.dir).toBe(direction(language));
    expect(plate!.closest('details')).toBeNull();
    expect(plate!.textContent).toContain(text(language, 'layers.hero.name'));
    expect(plate!.textContent).toContain(
      language === 'en' ? 'Low to high' : 'من الأدنى إلى الأعلى',
    );
    expect(
      plate!.querySelector('[data-fact-chip="reference"]')?.textContent,
    ).toBe('2025');
    const bands = layer.class_breaks![0]!.breaks;
    const swatches = [...plate!.querySelectorAll('[data-swatch]')];
    expect(
      swatches.map((swatch) => swatch.getAttribute('data-swatch')),
    ).toEqual(bands.map((band) => band.class_id));
    const chips = [...plate!.querySelectorAll('[data-fact-chip="compact"]')];
    expect(chips.map((chip) => chip.getAttribute('data-fact-id'))).toEqual(
      bands.map((band) => band.fact_id),
    );
    expect(chips[0]!.textContent).toContain(text(language, 'unit.ratio'));
    fireEvent.click(chips[1]!);
    expect(view.chain).toHaveBeenLastCalledWith(bands[1]!.fact_id);
    for (const zone of layer.not_ranked!) {
      const key = plate!.querySelector(
        `[data-excluded="${zone.reason_key}"] > [aria-hidden="true"]`,
      );
      expect(key).not.toBeNull();
      expect(key!.childNodes).toHaveLength(0);
      expect(plate!.textContent).toContain(
        text(language, `layers.not_ranked.${zone.reason_key}`),
      );
    }
    const controls = within(plate!);
    fireEvent.click(controls.getByText(text(language, 'layers.fc.method')));
    expect(view.chain).toHaveBeenLastCalledWith(
      layer.source_chain_fact_id,
      undefined,
      layer.key,
    );
    const toggle = controls.getByText(text(language, 'layers.fc.table'));
    fireEvent.click(toggle);
    const table = controls.getByRole('table');
    expect(
      [...table.querySelectorAll('[data-fact-id]')].map((chip) =>
        chip.getAttribute('data-fact-id'),
      ),
    ).toEqual(layer.features.map((feature) => feature.fact_id));
    expect(table.textContent).toContain('INVENTED-zone-a');
    for (const zone of layer.not_ranked!) {
      expect(table.textContent).toContain(
        text(language, `layers.not_ranked.${zone.reason_key}`),
      );
    }
    expect(inspector.open).toBe(false);
    fireEvent.click(inspector.querySelector('summary')!);
    expect(view.plate()).toBe(plate);
    const extra = {
      ...layer.features[0]!,
      feature_id: 'invented-unbound',
      fact_id: undefined,
    };
    await view.change({
      layerPayload: {
        ...view.props.layerPayload!,
        layers: [{ ...layer, features: [...layer.features, extra] }],
      },
    });
    const updated = view.plate()!;
    fireEvent.click(updated.querySelector('[data-action="show-as-table"]')!);
    expect(updated.querySelectorAll('table [data-fact-chip]')).toHaveLength(
      layer.features.length,
    );
    view.unmount();
  }
  const css = readFileSync('src/styles/answer.css', 'utf8');
  expect(css).toMatch(
    /\.active-legend\s*\{[^}]*inset-inline-start: var\(--eii-space-\d\);/,
  );
  expect(css).toMatch(/\.active-legend ul\s*\{[^}]*direction: ltr;/);
});

// DES-19. The map can paint fallback colours even when the CSS swatches
// are transparent, so check the variables consumed by the actual plate.
const ramps = {
  dark: ['#2f4a5e', '#3f6f86', '#5e97a6', '#9cc4bb', '#ebe3b0'],
  light: ['#cbc48e', '#93ad9b', '#63899a', '#3f6680', '#27425a'],
};

for (const [theme, colors] of Object.entries(ramps)) {
  it(`F11 resolves every scale colour in the ${theme} theme`, async () => {
    const sheet = document.createElement('style');
    sheet.textContent = CARD_STYLES.join('\n');
    document.head.append(sheet);
    document.documentElement.dataset.theme = theme;
    onTestFinished(() => {
      sheet.remove();
      delete document.documentElement.dataset.theme;
    });
    const { plate } = await mountedStage();
    const tokens = getComputedStyle(document.documentElement);
    const swatches = plate()!.querySelectorAll<HTMLElement>('[data-swatch]');
    const painted = [...swatches].map((swatch) => {
      const token = swatch.dataset.ramp!;
      expect(swatch.style.background).toBe(`var(${token})`);
      return tokens.getPropertyValue(token).trim();
    });
    expect(painted).toEqual(colors);
  });
}
