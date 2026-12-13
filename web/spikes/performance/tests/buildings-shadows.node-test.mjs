/** Behaviour tests for the buildings-shadows spike set. No frame rate is asserted. */
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { LightingEffect } from '@deck.gl/core';
import { SolidPolygonLayer } from '@deck.gl/layers';
import { ROAD_EXTENT, SCENE_CENTER } from '../config.mjs';
import { judgeSubmission, validateGate } from '../trace.mjs';
import { ladderFromInventory } from '../../../src/stage/frame-budget.ts';
import { pageHarness } from './page-harness.mjs';
import {
  BUILDINGS_LAYER_SET,
  BUILDINGS_TRACE_VERSION,
  drawBuildingsStep,
  measureBuildings,
  readInventoryCount,
} from '../buildings.ts';

const CONTRACT = 'eii.performance-trace';
const LOCK = `sha256:${'ab'.repeat(32)}`;
const NATIVE_AGENT =
  'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';
const HARDWARE_RENDERER = 'ANGLE (NVIDIA, synthetic adapter)';
const OWNER_CAPTURE = {
  role: 'owner',
  host: 'windows-native',
  browser: 'chrome',
  tracePath: 'web/spikes/performance/evidence/trace.buildings-shadows.json',
  sha256: LOCK,
};

function advancingClock() {
  let now = 0;
  return (callback) => {
    now += 1000;
    callback(now);
    return 1;
  };
}

function measurement(overrides = {}) {
  return {
    inventoryCount: 8,
    profile: 'gate',
    userAgent: 'Synthetic',
    webglRenderer: 'Synthetic',
    codeCommit: 'page',
    lockSha256: LOCK,
    requestFrame: advancingClock(),
    apply() {},
    ...overrides,
  };
}

test('buildings-shadows refuses without an inventory count and draws nothing', () => {
  const missing = readInventoryCount(
    new URLSearchParams(`layers=${BUILDINGS_LAYER_SET}`),
  );
  assert.equal(missing.ok, false);
  assert.equal(missing.reason, 'inventory_count_required');
  const empty = readInventoryCount(new URLSearchParams('inventory='));
  assert.equal(empty.ok, false);
  assert.equal(empty.reason, 'inventory_count_required');
  const absent = readInventoryCount(new URLSearchParams(''));
  assert.equal(absent.ok, false);
  assert.equal(absent.reason, 'inventory_count_required');
});

test('an invalid inventory token is refused by name and is not a default count', () => {
  for (const token of [
    '0',
    '-1',
    '1.5',
    '08',
    '1e2',
    ' 8',
    '8 ',
    'NaN',
    '+8',
  ]) {
    const read = readInventoryCount(
      new URLSearchParams([['inventory', token]]),
    );
    assert.equal(read.ok, false, token);
    assert.equal(read.reason, 'inventory_count_invalid', token);
  }
  const repeated = readInventoryCount(
    new URLSearchParams('inventory=8&inventory=9'),
  );
  assert.equal(repeated.ok, false);
  assert.equal(repeated.reason, 'inventory_count_invalid');
});

test('an invented count reads as that count', () => {
  const read = readInventoryCount(new URLSearchParams('inventory=8'));
  assert.equal(read.ok, true);
  assert.equal(read.count, 8);
});

test('buildings-shadows draws the extruded layer with shadows on', () => {
  const count = 8;
  const drawn = drawBuildingsStep(count);
  assert.equal(drawn.layers.length, 1);
  const layer = drawn.layers[0];
  assert.equal(layer instanceof SolidPolygonLayer, true);
  assert.equal(layer.props.extruded, true);
  assert.equal(layer.props.shadowEnabled, true);
  assert.equal(layer.props.data.length, count);
  assert.equal(drawn.shadowsOn, true);
  assert.equal(drawn.effects.length, 1);
  const effect = drawn.effects[0];
  assert.equal(effect instanceof LightingEffect, true);
  assert.equal(effect.props.sun.shadow, true);
  for (const row of layer.props.data) {
    for (const point of row.ring) {
      assert.ok(Math.abs(point[0] - SCENE_CENTER[0]) <= ROAD_EXTENT);
      assert.ok(Math.abs(point[1] - SCENE_CENTER[1]) <= ROAD_EXTENT);
    }
  }
});

test('drawBuildingsStep refuses a count that is not a positive integer', () => {
  assert.throws(() => drawBuildingsStep(0), {
    message: 'inventory_count_invalid',
  });
});

test('the recorder writes the buildings trace fields and runs one step per ladder rung', async () => {
  const count = 8;
  const ladder = ladderFromInventory(count);
  const applied = [];
  const trace = await measureBuildings(
    measurement({
      inventoryCount: count,
      apply(drawn) {
        applied.push(drawn);
      },
    }),
  );
  assert.equal(applied.length, ladder.length);
  assert.equal(applied[0].layers[0].props.extruded, true);
  assert.equal(applied[0].effects[0].props.sun.shadow, true);
  assert.equal(trace.contract, CONTRACT);
  assert.equal(trace.version, BUILDINGS_TRACE_VERSION);
  assert.equal(trace.provenance, 'Synthetic');
  assert.equal(trace.layerSet, BUILDINGS_LAYER_SET);
  assert.equal(trace.profile, 'gate');
  assert.equal(trace.inventoryCount, count);
  assert.equal(trace.steps.length, ladder.length);
  assert.deepEqual(
    trace.steps.map((step) => step.buildingCount),
    ladder,
  );
  assert.equal(
    trace.steps.every((step) => step.shadowsOn === true),
    true,
  );
  const first = trace.steps[0].timestamps;
  assert.equal(first.length >= 2, true);
  assert.equal(first[first.length - 1] - first[0] >= 30000, true);
  assert.equal(Object.hasOwn(trace, 'summary'), false);
  assert.deepEqual(judgeSubmission(trace), { ok: true });
});

test('a smoke profile is recorded as smoke and still writes the step fields', async () => {
  const trace = await measureBuildings(
    measurement({ profile: 'smoke', inventoryCount: 1 }),
  );
  assert.equal(trace.profile, 'smoke');
  assert.equal(trace.layerSet, BUILDINGS_LAYER_SET);
  assert.equal(trace.steps[0].shadowsOn, true);
  assert.equal(trace.steps[0].buildingCount, 1);
  assert.deepEqual(judgeSubmission(trace), { ok: true });
});

test('an unknown profile is refused by name', async () => {
  await assert.rejects(
    () => measureBuildings(measurement({ profile: 'tuned' })),
    { message: 'unknown-profile' },
  );
});

test('buildings qualification refuses an absent capture and keeps every other input', async () => {
  const trace = await measureBuildings(
    measurement({
      inventoryCount: 1,
      userAgent: NATIVE_AGENT,
      webglRenderer: HARDWARE_RENDERER,
    }),
  );
  const absent = validateGate(trace, BUILDINGS_LAYER_SET, null);
  assert.equal(absent.ok, false);
  assert.equal(absent.failure, 'missing-field');
});

test('buildings qualification refuses a non-native capture host', async () => {
  const trace = await measureBuildings(
    measurement({
      inventoryCount: 1,
      userAgent: NATIVE_AGENT,
      webglRenderer: HARDWARE_RENDERER,
    }),
  );
  const refused = validateGate(trace, BUILDINGS_LAYER_SET, {
    ...OWNER_CAPTURE,
    host: 'wsl',
  });
  assert.equal(refused.ok, false);
  assert.equal(refused.failure, 'non-native');
});

test('buildings qualification refuses a software renderer', async () => {
  const trace = await measureBuildings(
    measurement({
      inventoryCount: 1,
      userAgent: NATIVE_AGENT,
      webglRenderer: 'llvmpipe',
    }),
  );
  const refused = validateGate(trace, BUILDINGS_LAYER_SET, OWNER_CAPTURE);
  assert.equal(refused.ok, false);
  assert.equal(refused.failure, 'software-renderer');
});

test('the page refuses buildings-shadows when the address has no inventory count', async () => {
  const page = await pageHarness('', false, false, {
    search: `?layers=${BUILDINGS_LAYER_SET}`,
  });
  assert.equal(page.api.spike.failure, 'inventory_count_required');
  assert.equal(
    page.nodes.get('#map-failure').textContent,
    'refused: inventory_count_required',
  );
  assert.equal(page.orbit, undefined);
});
