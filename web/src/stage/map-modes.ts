/** Closed server availability. No browser setting or provider address. */
export type MapMode = 'open' | 'satellite' | 'photoreal';
export type ModeReason =
  | 'no_key'
  | 'no_address'
  | 'offline'
  | 'cap_reached'
  | 'count_unavailable'
  | 'network'
  | 'renderer_unavailable';
export type ModeAvailability =
  { available: true; reason: null } | { available: false; reason: ModeReason };
export type MapModes = Record<MapMode, ModeAvailability>;
export const MODE_NAMES: readonly MapMode[] = [
  'open',
  'satellite',
  'photoreal',
];
const REASONS: readonly string[] = [
  'no_key',
  'no_address',
  'offline',
  'cap_reached',
  'count_unavailable',
  'network',
];

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

export function parseModes(value: unknown): MapModes | null {
  if (
    !record(value) ||
    Object.keys(value).sort().join() !== [...MODE_NAMES].sort().join()
  )
    return null;
  for (const mode of MODE_NAMES) {
    const state = value[mode];
    if (
      !record(state) ||
      Object.keys(state).sort().join() !== 'available,reason'
    )
      return null;
    if (state.available === true && state.reason === null) continue;
    if (
      state.available !== false ||
      typeof state.reason !== 'string' ||
      !REASONS.includes(state.reason)
    )
      return null;
  }
  const result = value as MapModes;
  return result.open.available ? result : null;
}

export function selectedMode(requested: MapMode, modes: MapModes): MapMode {
  return modes[requested].available ? requested : 'open';
}
