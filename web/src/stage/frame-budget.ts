/**
 * Building cap from a native frame-rate trace, and the device scaler.
 * Docs/10 row "Spike frame-rate gate (slice S1)": at least 95% of frames
 * under 16.7 ms over a 30-second orbit. Counts are buildings. Shares are
 * dimensionless. Frame times are milliseconds. The floor is a rate per second,
 * converted to a frame time before any comparison.
 */

/** {ms} A frame is under the gate only when its interval is strictly below this. */
export const GATE_FRAME_BUDGET_MS = 16.7;
/** {1} Share of frames that must be under the budget. */
export const GATE_FRAME_SHARE_MINIMUM = 0.95;
/** {ms} The scripted orbit the gate is measured over. */
export const GATE_ORBIT_MS = 30_000;

/**
 * How many ladder steps are requested, including the full inventory.
 * A count of steps, not a building count.
 */
export const LADDER_STEP_COUNT = 4;
/**
 * {1} Dimensionless ratio of one step to the next larger step.
 * Not a building count. The last step is the inventory supplied at run time.
 */
export const LADDER_STEP_RATIO = 0.5;

/** {ms/s} Converts a rate per second into a frame time. */
export const MILLISECONDS_PER_SECOND = 1000;
/** {1/s} Shadows switch off when the measured rate is below this floor. */
export const SHADOW_FRAME_RATE_FLOOR_PER_SECOND = 30;

export const PERFORMANCE_CONTRACT = 'eii.performance-trace';
export const PERFORMANCE_PROVENANCE = 'Synthetic';
export const BUILDINGS_TRACE_VERSION = 2;
export const BUILDINGS_LAYER_SET = 'buildings-shadows';

export const BUILDINGS_TRACE_KEYS = [
  'contract',
  'version',
  'provenance',
  'seed',
  'layerSet',
  'profile',
  'codeCommit',
  'lockSha256',
  'userAgent',
  'webglRenderer',
  'steps',
] as const;

export const BUILDINGS_STEP_KEYS = [
  'buildingCount',
  'shadowsOn',
  'timestamps',
] as const;

export type BuildingStepTrace = {
  buildingCount: number;
  shadowsOn: boolean;
  timestamps: number[];
};

export type BuildingCapTrace = {
  contract: string;
  version: number;
  provenance: string;
  layerSet: string;
  profile: string;
  userAgent: string;
  steps: BuildingStepTrace[];
};

export type ScaledBudget = {
  /** {building} Effective cap. Never above the measured cap and never below 1. */
  cap: number;
  shadowsOn: boolean;
};

type OrbitMeasurement =
  | { ok: true; durationMs: number; share: number }
  | { ok: false; reason: string };

function positiveInteger(value: number): boolean {
  return typeof value === 'number' && Number.isSafeInteger(value) && value >= 1;
}

/** The user-agent half of the spike's native check. Headless and non-Windows agents are refused. */
export function isNativeUserAgent(userAgent: string): boolean {
  if (typeof userAgent !== 'string' || userAgent.includes('Headless'))
    return false;
  if (!userAgent.includes('Windows')) return false;
  if (userAgent.includes('Edg')) return true;
  return userAgent.includes('Chrome');
}

export function ladderFromInventory(count: number): number[] {
  if (!positiveInteger(count)) throw new Error('inventory_count_invalid');
  const raw: number[] = [];
  for (let index = 1; index <= LADDER_STEP_COUNT; index += 1) {
    const exponent = LADDER_STEP_COUNT - index;
    const ratio = LADDER_STEP_RATIO ** exponent;
    const scaled = Math.round(count * ratio);
    raw.push(Math.min(count, Math.max(1, scaled)));
  }
  raw[raw.length - 1] = count;
  const steps: number[] = [];
  for (const step of raw) {
    const previous = steps[steps.length - 1];
    if (previous === undefined || step > previous) steps.push(step);
  }
  if (steps[steps.length - 1] !== count) steps.push(count);
  return steps;
}

function measureOrbit(timestamps: readonly number[]): OrbitMeasurement {
  if (!Array.isArray(timestamps))
    return { ok: false, reason: 'invalid-timestamps' };
  if (timestamps.length < 2) return { ok: false, reason: 'empty-timestamps' };
  let under = 0;
  const intervals = timestamps.length - 1;
  for (let index = 1; index < timestamps.length; index += 1) {
    const previous = timestamps[index - 1];
    const current = timestamps[index];
    if (
      typeof previous !== 'number' ||
      typeof current !== 'number' ||
      !Number.isFinite(previous) ||
      !Number.isFinite(current)
    ) {
      return { ok: false, reason: 'non-finite-timestamp' };
    }
    if (!(current > previous))
      return { ok: false, reason: 'non-increasing-timestamps' };
    const intervalMs = current - previous;
    if (intervalMs < GATE_FRAME_BUDGET_MS) under += 1;
  }
  const first = timestamps[0]!;
  const last = timestamps[timestamps.length - 1]!;
  return { ok: true, durationMs: last - first, share: under / intervals };
}

function meetsGate(measured: { durationMs: number; share: number }): boolean {
  return (
    measured.durationMs >= GATE_ORBIT_MS &&
    measured.share >= GATE_FRAME_SHARE_MINIMUM
  );
}

function readSteps(steps: unknown): BuildingStepTrace[] {
  if (!Array.isArray(steps) || steps.length === 0)
    throw new Error('missing-step');
  return steps.map((step) => {
    if (step === null || typeof step !== 'object' || Array.isArray(step)) {
      throw new Error('missing-field');
    }
    const row = step as BuildingStepTrace;
    if (typeof row.shadowsOn !== 'boolean') throw new Error('missing-field');
    if (!Array.isArray(row.timestamps)) throw new Error('missing-field');
    return row;
  });
}

function assertIncreasing(counts: readonly number[]): void {
  for (let index = 0; index < counts.length; index += 1) {
    const count = counts[index]!;
    if (!positiveInteger(count)) throw new Error('ladder-not-increasing');
    if (index > 0 && count <= counts[index - 1]!)
      throw new Error('ladder-not-increasing');
  }
}

function assertCompleteLadder(counts: readonly number[]): void {
  const expected = ladderFromInventory(counts[counts.length - 1]!);
  if (expected.length !== counts.length) throw new Error('missing-step');
  for (let index = 0; index < expected.length; index += 1) {
    if (expected[index] !== counts[index]) throw new Error('missing-step');
  }
}

export function capFromTrace(trace: BuildingCapTrace): number {
  if (trace.contract !== PERFORMANCE_CONTRACT)
    throw new Error('wrong-contract');
  if (trace.version !== BUILDINGS_TRACE_VERSION)
    throw new Error('wrong-version');
  if (trace.provenance !== PERFORMANCE_PROVENANCE)
    throw new Error('wrong-provenance');
  if (trace.layerSet !== BUILDINGS_LAYER_SET)
    throw new Error('unknown-layer-set');
  if (trace.profile === 'smoke') throw new Error('smoke-profile');
  if (trace.profile !== 'gate') throw new Error('unknown-profile');
  if (!isNativeUserAgent(trace.userAgent)) throw new Error('non-native');
  const steps = readSteps(trace.steps);
  for (const step of steps) {
    if (step.shadowsOn === false) throw new Error('shadows-off');
  }
  const counts = steps.map((step) => step.buildingCount);
  assertIncreasing(counts);
  assertCompleteLadder(counts);
  let best: number | null = null;
  for (const step of steps) {
    const measured = measureOrbit(step.timestamps);
    if (!measured.ok) throw new Error(measured.reason);
    if (!meetsGate(measured)) continue;
    if (best === null || step.buildingCount > best) best = step.buildingCount;
  }
  if (best === null) throw new Error('frame-rate');
  return best;
}

/** {ms} Frame time at the shadow floor. Compared only with other frame times. */
export function shadowFrameTimeFloorMs(): number {
  return MILLISECONDS_PER_SECOND / SHADOW_FRAME_RATE_FLOOR_PER_SECOND;
}

export function scaledCap(cap: number, sampledFrameMs: number): ScaledBudget {
  if (!positiveInteger(cap)) throw new Error('shadow_cap_invalid');
  if (
    typeof sampledFrameMs !== 'number' ||
    !Number.isFinite(sampledFrameMs) ||
    sampledFrameMs <= 0
  ) {
    throw new Error('frame_time_invalid');
  }
  const withinBudget = sampledFrameMs <= GATE_FRAME_BUDGET_MS;
  const scaled = Math.floor((cap * GATE_FRAME_BUDGET_MS) / sampledFrameMs);
  const effective = withinBudget ? cap : Math.max(1, scaled);
  return {
    cap: effective,
    shadowsOn: sampledFrameMs <= shadowFrameTimeFloorMs(),
  };
}

export function createFrameSampler(input: {
  requestFrame: (callback: (nowMs: number) => void) => number;
  cancelFrame: (handle: number) => void;
  onFrame: (frameMs: number) => void;
}): { stop: () => void } {
  let stopped = false;
  let previous: number | null = null;
  let handle = 0;
  const tick = (nowMs: number) => {
    if (stopped) return;
    if (previous !== null) input.onFrame(nowMs - previous);
    previous = nowMs;
    handle = input.requestFrame(tick);
  };
  handle = input.requestFrame(tick);
  return {
    stop() {
      stopped = true;
      input.cancelFrame(handle);
    },
  };
}
