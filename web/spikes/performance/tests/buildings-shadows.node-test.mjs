/** Behaviour tests for the buildings-shadows spike set. No frame rate is asserted. */
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { test } from 'node:test';
import { LightingEffect } from '@deck.gl/core';
import { SolidPolygonLayer } from '@deck.gl/layers';
import {
  CAP_LABEL,
  CAP_VALUE,
  EMPTY_CANVAS_PROBE_MS,
  ORBIT_MS,
  ROAD_EXTENT,
  SCENE_CENTER,
  SEED,
  WALL_CSS_HEIGHT,
  WALL_CSS_WIDTH,
} from '../config.mjs';
import { startStaticServer } from '../server.mjs';
import { judgeSubmission, validateGate } from '../trace.mjs';
import * as budget from '../../../src/stage/frame-budget.ts';
import { pageHarness } from './page-harness.mjs';
import { temporaryFolder } from './temporary-folder.mjs';
import { ask } from './trace-request.mjs';
import {
  BUILDINGS_LAYER_SET,
  BUILDINGS_TRACE_VERSION,
  drawBuildingsStep,
  measureBuildings,
  readInventoryCount,
} from '../buildings.ts';

const CONTRACT = 'eii.performance-trace';
const { ladderFromInventory } = budget;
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

/** {ms} Passing gate orbit: 16 ms intervals cover the 30 s orbit and stay under 16.7 ms. */
function passingTimestamps() {
  const intervalMs = 16;
  const frames = Math.ceil(ORBIT_MS / intervalMs);
  const stamps = [0];
  for (let index = 0; index < frames; index += 1) {
    stamps.push(stamps[stamps.length - 1] + intervalMs);
  }
  return stamps;
}

function display(devicePixelRatio = 2, full = true) {
  const value = full ? devicePixelRatio : CAP_VALUE;
  return {
    canvas: { cssWidth: WALL_CSS_WIDTH, cssHeight: WALL_CSS_HEIGHT },
    drawingBuffer: budget.buildingBufferSize?.(value) ?? {
      width: WALL_CSS_WIDTH * value,
      height: WALL_CSS_HEIGHT * value,
    },
    devicePixelRatio,
    cap: { value, label: full ? 'FULL' : CAP_LABEL },
    textPixelRatio: devicePixelRatio,
  };
}

function passingBuildingsTrace(overrides = {}) {
  const inventoryCount = 1;
  const ladder = ladderFromInventory(inventoryCount);
  return {
    contract: CONTRACT,
    version: 3,
    provenance: 'Synthetic',
    seed: SEED,
    layerSet: BUILDINGS_LAYER_SET,
    profile: 'gate',
    codeCommit: 'page',
    lockSha256: LOCK,
    userAgent: NATIVE_AGENT,
    webglRenderer: HARDWARE_RENDERER,
    ...display(),
    inventoryCount,
    steps: ladder.map((buildingCount) => ({
      buildingCount,
      shadowsOn: true,
      timestamps: passingTimestamps(),
    })),
    ...overrides,
  };
}

function gate(trace) {
  return validateGate(trace, BUILDINGS_LAYER_SET, OWNER_CAPTURE);
}

test('v3 contract: accepts a full wall at the display ratio', () => {
  const trace = passingBuildingsTrace();
  assert.deepEqual(gate(trace), { ok: true });
  assert.deepEqual(trace.drawingBuffer, { width: 3840, height: 2160 });
  assert.deepEqual(judgeSubmission(trace), { ok: true });
});

test('v3 contract: version alone still lacks the display fields', () => {
  const trace = passingBuildingsTrace();
  for (const key of Object.keys(display())) delete trace[key];
  assert.deepEqual(gate(trace), { ok: false, failure: 'missing-field' });
});

test('v3 contract: capped and full walls scale independently of text', () => {
  for (let eighths = 8; eighths <= 24; eighths += 1) {
    for (const full of [false, true]) {
      const trace = passingBuildingsTrace(display(eighths / 8, full));
      assert.deepEqual(gate(trace), { ok: true });
      assert.deepEqual(trace.drawingBuffer, {
        width: full ? 240 * eighths : 1920,
        height: full ? 135 * eighths : 1080,
      });
    }
  }
});

for (const [name, change, failure] of [
  ['map below display', { cap: { value: 1, label: 'FULL' } }, 'wrong-cap'],
  ['unknown label', { cap: { value: 2, label: 'other' } }, 'wrong-cap'],
  ['baseline value', { cap: { value: 2, label: CAP_LABEL } }, 'wrong-cap'],
  ['zero ratio', { devicePixelRatio: 0 }, 'missing-ratio'],
  ['nonfinite ratio', { devicePixelRatio: Infinity }, 'missing-ratio'],
  ['string ratio', { devicePixelRatio: '2' }, 'missing-ratio'],
  ['text ratio', { textPixelRatio: 1 }, 'text-ratio-mismatch'],
  [
    'CSS width',
    { canvas: { cssWidth: 1919, cssHeight: 1080 } },
    'wrong-viewport',
  ],
  [
    'CSS height',
    { canvas: { cssWidth: 1920, cssHeight: 1079 } },
    'wrong-viewport',
  ],
  [
    'buffer width',
    { drawingBuffer: { width: 3839, height: 2160 } },
    'dimension-mismatch',
  ],
  [
    'buffer height',
    { drawingBuffer: { width: 3840, height: 2159 } },
    'dimension-mismatch',
  ],
  [
    'unrepresentable buffer',
    display(Number.MAX_VALUE),
    'dimension-mismatch',
  ],
  ['zero buffer', display(Number.MIN_VALUE), 'dimension-mismatch'],
]) {
  test(`v3 contract: ${name} gives ${failure}`, () => {
    const trace = passingBuildingsTrace(change);
    assert.deepEqual(gate(trace), { ok: false, failure });
    assert.deepEqual(judgeSubmission(trace), { ok: false, failure });
  });
}

for (const key of Object.keys(display())) {
  test(`v3 contract: missing ${key} gives missing-field`, () => {
    const trace = passingBuildingsTrace();
    const inherited = { [key]: trace[key] };
    delete trace[key];
    const refused = { ok: false, failure: 'missing-field' };
    assert.deepEqual(gate(trace), refused);
    assert.deepEqual(judgeSubmission(trace), refused);
    assert.deepEqual(gate(Object.setPrototypeOf(trace, inherited)), refused);
  });
}

for (const key of ['canvas', 'drawingBuffer', 'cap']) {
  test(`v3 contract: ${key} is closed`, () => {
    const trace = passingBuildingsTrace();
    assert.deepEqual(gate(trace), { ok: true });
    trace[key].unexpected = true;
    assert.deepEqual(gate(trace), { ok: false, failure: 'unknown-field' });
    for (const bad of [null, [], {}]) {
      trace[key] = bad;
      assert.deepEqual(gate(trace), { ok: false, failure: 'missing-field' });
    }
  });
}

/** {ms} One recorded frame. Under the 16.7 ms gate budget. */
const RECORDED_FRAME_MS = 16;
/** {ms} Injected empty-canvas step, above the 17.5 ms probe ceiling. */
const SLOW_INJECTED_FRAME_MS = 40;
const SLOW_PROBE_ORIGIN_MS = 7;
const CAPPED_PROBE_ORIGIN_MS = 4;

/** Asynchronous clock. Each requested frame advances by intervalMs. */
function asyncFrameClock(intervalMs) {
  let now = 0;
  return (callback) => {
    return setImmediate(() => {
      now += intervalMs;
      callback(now);
    });
  };
}

/**
 * Drives emptyCanvasTimestamps. A planted clock resolves with no frame queued,
 * so a missing callback is the planted path and the assertion sees those stamps.
 */
function driveInjectedTicks(page, ticks) {
  for (const time of ticks) {
    try {
      page.tick(time);
    } catch (error) {
      if (error instanceof TypeError) return;
      throw error;
    }
  }
}

function injectedProbeTicks(originMs) {
  return [
    originMs,
    originMs + SLOW_INJECTED_FRAME_MS,
    originMs + EMPTY_CANVAS_PROBE_MS,
  ];
}

function measurement(overrides = {}) {
  return {
    display: display(),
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
  assert.equal(trace.userAgent, 'Synthetic');
  assert.equal(trace.webglRenderer, 'Synthetic');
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

test('buildings qualification accepts a native capture when every frame meets the gate', () => {
  const accepted = validateGate(
    passingBuildingsTrace(),
    BUILDINGS_LAYER_SET,
    OWNER_CAPTURE,
  );
  assert.equal(accepted.ok, true);
});

test('buildings qualification refuses an absent capture and keeps every other input', () => {
  const absent = validateGate(
    passingBuildingsTrace(),
    BUILDINGS_LAYER_SET,
    null,
  );
  assert.equal(absent.ok, false);
  assert.equal(absent.failure, 'missing-field');
});

test('buildings qualification refuses a non-native capture host', () => {
  const refused = validateGate(passingBuildingsTrace(), BUILDINGS_LAYER_SET, {
    ...OWNER_CAPTURE,
    host: 'wsl',
  });
  assert.equal(refused.ok, false);
  assert.equal(refused.failure, 'non-native');
});

test('buildings qualification refuses a software renderer', () => {
  const refused = validateGate(
    passingBuildingsTrace({ webglRenderer: 'llvmpipe' }),
    BUILDINGS_LAYER_SET,
    OWNER_CAPTURE,
  );
  assert.equal(refused.ok, false);
  assert.equal(refused.failure, 'software-renderer');
});

test('buildings qualification refuses the planted passing adapter by name', () => {
  const refused = validateGate(
    passingBuildingsTrace({ webglRenderer: 'Synthetic passing adapter' }),
    BUILDINGS_LAYER_SET,
    OWNER_CAPTURE,
  );
  assert.equal(refused.ok, false);
  assert.equal(refused.failure, 'synthetic-renderer');
});

test('a passing buildings submission refuses only a zero inventory count', () => {
  const trace = passingBuildingsTrace();
  const accepted = validateGate(trace, BUILDINGS_LAYER_SET, OWNER_CAPTURE);
  assert.equal(accepted.ok, true);
  const zero = validateGate(
    { ...trace, inventoryCount: 0 },
    BUILDINGS_LAYER_SET,
    OWNER_CAPTURE,
  );
  assert.equal(zero.ok, false);
  assert.equal(zero.failure, 'inventory_count_invalid');
});

/** Coverage-only: judgeSubmission already refuses a zero inventory on the parent. */
test('judgeSubmission accepts a passing trace and refuses only a zero inventory count', () => {
  const trace = passingBuildingsTrace();
  assert.deepEqual(judgeSubmission(trace), { ok: true });
  assert.deepEqual(judgeSubmission({ ...trace, inventoryCount: 0 }), {
    ok: false,
    failure: 'inventory_count_invalid',
  });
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

test('a buildings gate does not adopt a planted passing renderer', async () => {
  const page = await pageHarness('', false, false, {
    search: `?profile=gate&layers=${BUILDINGS_LAYER_SET}&inventory=1&plant=slow-scene`,
    renderer: 'llvmpipe',
  });
  assert.equal(page.window.__spike.webglRenderer, 'llvmpipe');
  assert.equal(page.window.__spike.failure, 'software-renderer');
  assert.equal(page.requests.length, 0);
  assert.equal(page.window.__spike.qualification, '');
});

test('a failed buildings probe states only the refusal reason', async () => {
  const slowProbeMs = 50;
  const page = await pageHarness('', false, false, {
    search: `?profile=gate&layers=${BUILDINGS_LAYER_SET}&inventory=1&plant=capped-frame-rate`,
    frameStepMs: slowProbeMs,
  });
  assert.equal(page.window.__spike.failure, 'capped-frame-rate');
  assert.equal(
    page.nodes.get('#map-failure').textContent,
    'refused: capped-frame-rate',
  );
  assert.equal(page.window.__spike.webglRenderer, 'Synthetic hardware adapter');
});

test('a buildings slow scene with an accepted renderer refuses capped-frame-rate before recording', async () => {
  const page = await pageHarness('', false, false, {
    search: `?profile=gate&layers=${BUILDINGS_LAYER_SET}&inventory=1&plant=slow-scene`,
    renderer: 'Synthetic hardware adapter',
    frameStepMs: SLOW_INJECTED_FRAME_MS,
  });
  assert.equal(page.window.__spike.webglRenderer, 'Synthetic hardware adapter');
  assert.equal(page.buildingsPageCalls.length, 0);
  assert.equal(page.window.__spike.failure, 'capped-frame-rate');
  assert.equal(
    page.nodes.get('#map-failure').textContent,
    'refused: capped-frame-rate',
  );
  assert.equal(page.requests.length, 0);
  assert.equal(page.orbit, undefined);
});

test('buildings empty-canvas times for the passing plants are the injected ticks', async () => {
  const page = await pageHarness('', false, false, {
    search: `?layers=${BUILDINGS_LAYER_SET}`,
  });
  const slowTicks = injectedProbeTicks(SLOW_PROBE_ORIGIN_MS);
  const slowPending = page.api.emptyCanvasTimestamps(
    'slow-scene',
    BUILDINGS_LAYER_SET,
  );
  driveInjectedTicks(page, slowTicks);
  assert.deepEqual(Array.from(await slowPending), slowTicks);
  const cappedTicks = injectedProbeTicks(CAPPED_PROBE_ORIGIN_MS);
  const cappedPending = page.api.emptyCanvasTimestamps(
    'capped-frame-rate',
    BUILDINGS_LAYER_SET,
  );
  driveInjectedTicks(page, cappedTicks);
  assert.deepEqual(Array.from(await cappedPending), cappedTicks);
});

/** Coverage-only: the recorder already stores the agent and renderer on the parent. */
test('a recorded buildings trace keeps the supplied agent and renderer and refuses one qualification change', async () => {
  const trace = await measureBuildings(
    measurement({
      inventoryCount: 1,
      userAgent: NATIVE_AGENT,
      webglRenderer: HARDWARE_RENDERER,
      requestFrame: asyncFrameClock(RECORDED_FRAME_MS),
    }),
  );
  assert.equal(trace.userAgent, NATIVE_AGENT);
  assert.equal(trace.webglRenderer, HARDWARE_RENDERER);
  const accepted = validateGate(trace, BUILDINGS_LAYER_SET, OWNER_CAPTURE);
  assert.equal(accepted.ok, true);
  const absent = validateGate(trace, BUILDINGS_LAYER_SET, null);
  assert.equal(absent.ok, false);
  assert.equal(absent.failure, 'missing-field');
  const foreign = validateGate(trace, BUILDINGS_LAYER_SET, {
    ...OWNER_CAPTURE,
    host: 'wsl',
  });
  assert.equal(foreign.ok, false);
  assert.equal(foreign.failure, 'non-native');
  const software = validateGate(
    { ...trace, webglRenderer: 'llvmpipe' },
    BUILDINGS_LAYER_SET,
    OWNER_CAPTURE,
  );
  assert.equal(software.ok, false);
  assert.equal(software.failure, 'software-renderer');
  const planted = validateGate(
    { ...trace, webglRenderer: 'Synthetic passing adapter' },
    BUILDINGS_LAYER_SET,
    OWNER_CAPTURE,
  );
  assert.equal(planted.ok, false);
  assert.equal(planted.failure, 'synthetic-renderer');
});

test('the server names a buildings smoke trace smoke-profile', async () => {
  const root = temporaryFolder('eii-perf-buildings-smoke-');
  const sink = path.join(root, 'sink');
  const evidenceDir = path.join(root, 'evidence');
  fs.mkdirSync(evidenceDir);
  fs.writeFileSync(path.join(root, 'index.html'), '<p>synthetic spike</p>\n');
  let serial = 0;
  const started = await startStaticServer({
    mode: 'development',
    root,
    sink,
    evidenceDir,
    native: false,
    traceName: () => {
      serial += 1;
      return `buildings-shadows.smoke-${serial}.json`;
    },
  });
  assert.equal(started.ok, true, started.failure);
  try {
    for (const webglRenderer of ['', HARDWARE_RENDERER]) {
      const trace = passingBuildingsTrace({
        profile: 'smoke',
        webglRenderer,
        steps: [
          {
            buildingCount: 1,
            shadowsOn: true,
            timestamps: [0, 16],
          },
        ],
      });
      const posted = await ask(started.origin, {
        path: '/__perf/trace',
        method: 'POST',
        body: JSON.stringify(trace),
      });
      assert.equal(posted.status, 200, posted.body);
      const receipt = JSON.parse(posted.body);
      assert.equal(receipt.ok, true);
      assert.equal(receipt.qualification, 'smoke-profile');
    }
  } finally {
    await started.close();
    fs.rmSync(root, { recursive: true, force: true });
  }
});
