import { cellToCenterChild, cellToChildren, getRes0Cells } from 'h3-js';
import { expect, it } from 'vitest';

import { factId } from '../fixtures/facts';
import { layerRegistry } from '../fixtures/layer-registry';
import { basePayload } from '../fixtures/layers';
import { deckLayers } from '../../src/stage/layers/overlay';
import { acceptPayload } from '../../src/stage/layers/refuse';

// Topological test cells only: no coordinate, place or released frame is read.
it.each([0, 4, 10])(
  'draws exactly the invented frame children of source pair %s',
  (offset) => {
    const parents = getRes0Cells()
      .slice(offset, offset + 2)
      .map((cell) => cellToCenterChild(cell, 8));
    const frameCells = parents.flatMap((cell) => cellToChildren(cell, 9));
    const payload = basePayload({
      layers: [
        {
          key: 'night_lights',
          visible: true,
          source_chain_fact_id: factId(0),
          source_id: 'src_places',
          features: parents.map((cell, index) => ({
            feature_id: `night:${cell}`,
            metric_key: 'radiance_class',
            provenance: 'public',
            subject: 'statistic',
            geometry_kind: 'hex',
            cell,
            resolution: 8,
            fact_id: factId(index),
            class_id: 'band_low',
          })),
        },
      ],
      night: {
        month: '2026-03',
        direction: 'higher',
        class_id: 'band_low',
        unit: 'radiance_nw_cm2_sr',
        caveat_key: 'night_lights_not_activity',
      },
    });
    const registry = layerRegistry(
      parents.map((_, index) => ({
        id: factId(index),
        metric: 'radiance_class',
        table: 'pub_night_lights',
      })),
    );
    const accepted = acceptPayload(payload, registry);
    expect(accepted.ok).toBe(true);
    if (!accepted.ok) throw new Error(accepted.code);
    const layers = deckLayers(accepted.draw.layers, null);
    expect(layers).toHaveLength(1);
    const hex = layers[0]!;
    expect(hex.id).toBe('night_lights:H3HexagonLayer');
    // deck.gl holds constructor-supplied async data here before layer setup.
    const supplied = hex.props as unknown as Record<
      symbol,
      { data: { cell: string; factId: string }[] }
    >;
    const rows =
      supplied[Symbol.for('asyncPropOriginal')]?.data ??
      supplied[Symbol.for('asyncPropResolved')]!.data;
    const getHexagon = hex.props.getHexagon as (row: unknown) => string;
    const drawn = rows.map(getHexagon);
    expect(new Set(drawn)).toEqual(new Set(frameCells));
    expect(drawn).toHaveLength(frameCells.length);
    for (const [index, parent] of parents.entries()) {
      expect(
        new Set(
          rows.filter((row) => row.factId === factId(index)).map(getHexagon),
        ),
      ).toEqual(new Set(cellToChildren(parent, 9)));
    }
    // P3 boundary: neither payload nor adapter has a frame mask. All children
    // survive, including one omitted from this deliberately partial test frame.
    expect(new Set(drawn)).not.toEqual(new Set(frameCells.slice(1)));
    expect(drawn).toContain(frameCells[0]);
  },
);
