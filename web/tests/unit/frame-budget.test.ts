/** Behaviour tests for the building-cap ladder, the native-trace cap and the device scaler. */
import { describe, expect, it } from 'vitest';

import {
  BUILDINGS_LAYER_SET,
  BUILDINGS_TRACE_VERSION,
  GATE_FRAME_BUDGET_MS,
  GATE_FRAME_SHARE_MINIMUM,
  GATE_ORBIT_MS,
  LADDER_STEP_COUNT,
  LADDER_STEP_RATIO,
  MILLISECONDS_PER_SECOND,
  SHADOW_FRAME_RATE_FLOOR_PER_SECOND,
  capFromTrace,
  createFrameSampler,
  ladderFromInventory,
  scaledCap,
  type BuildingCapTrace,
  type BuildingStepTrace,
} from '../../src/stage/frame-budget';

const CONTRACT = 'eii.performance-trace';
const NATIVE_AGENT =
  'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';

function reasonOf(run: () => unknown): string {
  try {
    run();
  } catch (error) {
    return error instanceof Error ? error.message : '';
  }
  return '';
}

/** {ms} timestamps. Each run appends `count` intervals of `intervalMs`. */
function timestamps(
  runs: readonly { intervalMs: number; count: number }[],
): number[] {
  const stamps = [0];
  for (const run of runs) {
    for (let index = 0; index < run.count; index += 1) {
      stamps.push(stamps[stamps.length - 1]! + run.intervalMs);
    }
  }
  return stamps;
}

function fastOrbit(): number[] {
  const frames = Math.ceil(GATE_ORBIT_MS / 16);
  return timestamps([{ intervalMs: 16, count: frames }]);
}

function slowOrbit(): number[] {
  const frames = Math.ceil(GATE_ORBIT_MS / 32);
  return timestamps([{ intervalMs: 32, count: frames }]);
}

function shareOrbit(under: number, over: number): number[] {
  return timestamps([
    { intervalMs: 16, count: under },
    { intervalMs: 20, count: over },
  ]);
}

function stepsFor(
  counts: readonly number[],
  frames: (index: number) => number[],
): BuildingStepTrace[] {
  return counts.map((buildingCount, index) => ({
    buildingCount,
    shadowsOn: true,
    timestamps: frames(index),
  }));
}

function gateTrace(
  steps: readonly BuildingStepTrace[],
  patch: Partial<BuildingCapTrace> = {},
): BuildingCapTrace {
  return {
    contract: CONTRACT,
    version: BUILDINGS_TRACE_VERSION,
    provenance: 'Synthetic',
    layerSet: BUILDINGS_LAYER_SET,
    profile: 'gate',
    userAgent: NATIVE_AGENT,
    steps: [...steps],
    ...patch,
  };
}

describe('ladderFromInventory (behaviour)', () => {
  it('keeps the step count and the spacing free of any building count', () => {
    expect(LADDER_STEP_COUNT).toBeGreaterThan(1);
    expect(Number.isInteger(LADDER_STEP_COUNT)).toBe(true);
    expect(LADDER_STEP_RATIO).toBeGreaterThan(0);
    expect(LADDER_STEP_RATIO).toBeLessThan(1);
  });

  it.each([1, 8, 50])(
    'returns a strictly increasing ladder whose last step is the invented inventory %s',
    (count) => {
      const ladder = ladderFromInventory(count);
      expect(ladder.length).toBeGreaterThan(0);
      expect(ladder[ladder.length - 1]).toBe(count);
      for (const step of ladder) {
        expect(Number.isInteger(step)).toBe(true);
        expect(step).toBeGreaterThan(0);
      }
      for (let index = 1; index < ladder.length; index += 1) {
        expect(ladder[index]).toBeGreaterThan(ladder[index - 1]!);
      }
    },
  );

  it('collapses an inventory of one building to that single step', () => {
    expect(ladderFromInventory(1)).toEqual([1]);
  });

  it('follows each invented inventory rather than one fixed ladder', () => {
    const small = ladderFromInventory(8);
    const large = ladderFromInventory(50);
    expect(small[small.length - 1]).toBe(8);
    expect(large[large.length - 1]).toBe(50);
    expect(small).not.toEqual(large);
  });

  it('stays strictly increasing for every invented inventory from 1 to 40', () => {
    for (let count = 1; count <= 40; count += 1) {
      const ladder = ladderFromInventory(count);
      expect(ladder[ladder.length - 1]).toBe(count);
      for (let index = 1; index < ladder.length; index += 1) {
        expect(ladder[index]).toBeGreaterThan(ladder[index - 1]!);
      }
    }
  });

  it.each([
    0,
    -1,
    1.5,
    Number.NaN,
    Number.POSITIVE_INFINITY,
    Number.MAX_SAFE_INTEGER + 1,
  ])('refuses an invalid inventory count %s by name', (count) => {
    expect(reasonOf(() => ladderFromInventory(count))).toBe(
      'inventory_count_invalid',
    );
  });

  it('refuses a non-number inventory count by name', () => {
    expect(reasonOf(() => ladderFromInventory('8' as unknown as number))).toBe(
      'inventory_count_invalid',
    );
  });
});

describe('capFromTrace (behaviour)', () => {
  it('names the slice S1 gate as 95 percent of frames under 16.7 ms over 30 seconds', () => {
    expect(GATE_FRAME_SHARE_MINIMUM).toBe(0.95);
    expect(GATE_FRAME_BUDGET_MS).toBe(16.7);
    expect(GATE_ORBIT_MS).toBe(30000);
    expect(BUILDINGS_TRACE_VERSION).toBe(2);
    expect(BUILDINGS_LAYER_SET).toBe('buildings-shadows');
  });

  it('returns the full inventory when every ladder step meets the gate', () => {
    const ladder = ladderFromInventory(8);
    const cap = capFromTrace(gateTrace(stepsFor(ladder, () => fastOrbit())));
    expect(cap).toBe(ladder[ladder.length - 1]);
  });

  it('returns the largest passing step when the top step fails the gate', () => {
    const ladder = ladderFromInventory(8);
    expect(ladder.length).toBeGreaterThan(1);
    const cap = capFromTrace(
      gateTrace(
        stepsFor(ladder, (index) =>
          index === ladder.length - 1 ? slowOrbit() : fastOrbit(),
        ),
      ),
    );
    expect(cap).toBe(ladder[ladder.length - 2]);
  });

  it('keeps a step whose share is exactly the 95 percent gate', () => {
    const cap = capFromTrace(
      gateTrace(stepsFor([1], () => shareOrbit(1900, 100))),
    );
    expect(cap).toBe(1);
  });

  it('the slice S1 gate refuses a step at 90 percent of frames under 16.7 ms', () => {
    expect(
      reasonOf(() =>
        capFromTrace(gateTrace(stepsFor([1], () => shareOrbit(1800, 200)))),
      ),
    ).toBe('frame-rate');
  });

  it('does not count a frame of exactly 16.7 ms as under the budget', () => {
    const frames = Math.ceil(GATE_ORBIT_MS / GATE_FRAME_BUDGET_MS);
    expect(
      reasonOf(() =>
        capFromTrace(
          gateTrace(
            stepsFor([1], () =>
              timestamps([{ intervalMs: GATE_FRAME_BUDGET_MS, count: frames }]),
            ),
          ),
        ),
      ),
    ).toBe('frame-rate');
  });

  it('refuses a short orbit that never reaches 30 seconds', () => {
    expect(
      reasonOf(() =>
        capFromTrace(
          gateTrace(
            stepsFor([1], () => timestamps([{ intervalMs: 16, count: 10 }])),
          ),
        ),
      ),
    ).toBe('frame-rate');
  });

  it('refuses a smoke profile by the spike name', () => {
    const ladder = ladderFromInventory(8);
    expect(
      reasonOf(() =>
        capFromTrace(
          gateTrace(
            stepsFor(ladder, () => fastOrbit()),
            { profile: 'smoke' },
          ),
        ),
      ),
    ).toBe('smoke-profile');
  });

  it('refuses a trace that is not native', () => {
    const ladder = ladderFromInventory(8);
    expect(
      reasonOf(() =>
        capFromTrace(
          gateTrace(
            stepsFor(ladder, () => fastOrbit()),
            {
              userAgent: `${NATIVE_AGENT} Headless`,
            },
          ),
        ),
      ),
    ).toBe('non-native');
  });

  it('refuses a trace whose user agent is not a Windows browser', () => {
    expect(
      reasonOf(() =>
        capFromTrace(
          gateTrace(
            stepsFor([1], () => fastOrbit()),
            {
              userAgent: NATIVE_AGENT.replace('Windows', 'Linux'),
            },
          ),
        ),
      ),
    ).toBe('non-native');
  });

  it('refuses a step with shadows off', () => {
    const ladder = ladderFromInventory(8);
    const steps = stepsFor(ladder, () => fastOrbit());
    steps[1] = { ...steps[1]!, shadowsOn: false };
    expect(reasonOf(() => capFromTrace(gateTrace(steps)))).toBe('shadows-off');
  });

  it('refuses a missing ladder step', () => {
    const ladder = ladderFromInventory(50);
    expect(ladder.length).toBeGreaterThan(2);
    const kept = ladder.filter((_, index) => index !== 1);
    expect(
      reasonOf(() =>
        capFromTrace(gateTrace(stepsFor(kept, () => fastOrbit()))),
      ),
    ).toBe('missing-step');
  });

  it('refuses a ladder that is not strictly increasing', () => {
    const ladder = ladderFromInventory(8);
    const counts = [...ladder];
    counts[1] = counts[0]!;
    expect(
      reasonOf(() =>
        capFromTrace(gateTrace(stepsFor(counts, () => fastOrbit()))),
      ),
    ).toBe('ladder-not-increasing');
  });

  it('refuses an unknown profile by the spike name', () => {
    expect(
      reasonOf(() =>
        capFromTrace(
          gateTrace(
            stepsFor([1], () => fastOrbit()),
            { profile: 'tuned' },
          ),
        ),
      ),
    ).toBe('unknown-profile');
  });

  it('refuses the wrong contract', () => {
    expect(
      reasonOf(() =>
        capFromTrace(
          gateTrace(
            stepsFor([1], () => fastOrbit()),
            { contract: 'other' },
          ),
        ),
      ),
    ).toBe('wrong-contract');
  });

  it('refuses the wrong version', () => {
    expect(
      reasonOf(() =>
        capFromTrace(
          gateTrace(
            stepsFor([1], () => fastOrbit()),
            { version: 1 },
          ),
        ),
      ),
    ).toBe('wrong-version');
  });

  it('refuses the wrong provenance', () => {
    expect(
      reasonOf(() =>
        capFromTrace(
          gateTrace(
            stepsFor([1], () => fastOrbit()),
            { provenance: 'Public' },
          ),
        ),
      ),
    ).toBe('wrong-provenance');
  });

  it('refuses the wrong layer set', () => {
    expect(
      reasonOf(() =>
        capFromTrace(
          gateTrace(
            stepsFor([1], () => fastOrbit()),
            {
              layerSet: 'hexagons-particles',
            },
          ),
        ),
      ),
    ).toBe('unknown-layer-set');
  });

  it('refuses a step whose timestamps do not increase', () => {
    expect(
      reasonOf(() => capFromTrace(gateTrace(stepsFor([1], () => [0, 16, 16])))),
    ).toBe('non-increasing-timestamps');
  });

  it('refuses a step with fewer than two timestamps', () => {
    expect(
      reasonOf(() => capFromTrace(gateTrace(stepsFor([1], () => [0])))),
    ).toBe('empty-timestamps');
  });

  it('refuses a non-boolean shadows flag as a missing field', () => {
    const steps = stepsFor([1], () => fastOrbit());
    (steps[0] as { shadowsOn: unknown }).shadowsOn = 'yes';
    expect(reasonOf(() => capFromTrace(gateTrace(steps)))).toBe(
      'missing-field',
    );
  });
});

describe('scaledCap (behaviour)', () => {
  const cap = 8;

  it('never rises as the measured frame time grows', () => {
    const times = [10, 16.7, 20, 34, 50, 100];
    let previous = scaledCap(cap, times[0]!).cap;
    for (const time of times.slice(1)) {
      const next = scaledCap(cap, time).cap;
      expect(next).toBeLessThanOrEqual(previous);
      previous = next;
    }
    expect(scaledCap(cap, 100).cap).toBeLessThan(scaledCap(cap, 10).cap);
  });

  it('never goes above the measured cap', () => {
    expect(scaledCap(cap, 10).cap).toBe(cap);
    expect(scaledCap(cap, 1).cap).toBeLessThanOrEqual(cap);
  });

  it('never goes below one building', () => {
    expect(scaledCap(1, 100).cap).toBe(1);
    expect(scaledCap(cap, 10_000).cap).toBeGreaterThanOrEqual(1);
  });

  it('switches shadows off below the frame-rate floor and keeps them on at the floor', () => {
    const floorMs =
      MILLISECONDS_PER_SECOND / SHADOW_FRAME_RATE_FLOOR_PER_SECOND;
    expect(SHADOW_FRAME_RATE_FLOOR_PER_SECOND).toBeGreaterThan(0);
    expect(scaledCap(cap, floorMs).shadowsOn).toBe(true);
    expect(scaledCap(cap, floorMs + 1).shadowsOn).toBe(false);
    expect(scaledCap(cap, 10).shadowsOn).toBe(true);
  });

  it('returns the effective cap and the shadow switch as one object', () => {
    const scaled = scaledCap(cap, 10);
    expect(Object.keys(scaled).sort()).toEqual(['cap', 'shadowsOn']);
  });

  it.each([0, -1, 1.5, Number.NaN])(
    'refuses an invalid cap %s by name',
    (value) => {
      expect(reasonOf(() => scaledCap(value, 16))).toBe('shadow_cap_invalid');
    },
  );

  it.each([0, -1, Number.NaN, Number.POSITIVE_INFINITY])(
    'refuses an invalid frame time %s by name',
    (time) => {
      expect(reasonOf(() => scaledCap(cap, time))).toBe('frame_time_invalid');
    },
  );
});

describe('createFrameSampler (behaviour)', () => {
  it('reports frame intervals from an injected clock and stops', () => {
    const times = [0, 16, 40];
    const seen: number[] = [];
    let pending: ((nowMs: number) => void) | null = null;
    const sampler = createFrameSampler({
      requestFrame(callback) {
        pending = callback;
        return 7;
      },
      cancelFrame() {},
      onFrame(frameMs) {
        seen.push(frameMs);
      },
    });
    for (const time of times) pending!(time);
    sampler.stop();
    pending!(100);
    const expected: number[] = [];
    for (let index = 1; index < times.length; index += 1) {
      expected.push(times[index]! - times[index - 1]!);
    }
    expect(seen).toEqual(expected);
  });
});
