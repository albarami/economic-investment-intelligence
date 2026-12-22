/** Closed weight transport and private ownership of the active rank reply. */

export type DriveWeight = 'standard' | 'reduced';

export interface RankRequest {
  weight: DriveWeight;
}

export interface RankResponse {
  computed?: boolean;
  invocation?: string;
  weight?: string;
  ordered_keys?: string[];
  records?: Record<string, unknown>;
  web_records?: Record<string, unknown>;
  registry_input?: Record<string, unknown>;
  release_id?: string;
  cohort?: Record<string, unknown> | null;
  refusal?: { code: string; path: string };
}

export type RankTransport = (request: RankRequest) => Promise<RankResponse>;

export interface RankActionState {
  generation: number;
  active: string | null;
  release: string | null;
}

const ALLOWED = new Set<DriveWeight>(['standard', 'reduced']);

let generation = 0;
let active: string | null = null;
let release: string | null = null;

export function resetRankAction(): void {
  generation = 0;
  active = null;
  release = null;
}

export function rankActionState(): RankActionState {
  return { generation, active, release };
}

export function closedWeight(value: unknown): DriveWeight | null {
  return value === 'standard' || value === 'reduced' ? value : null;
}

export async function submitCompanyRank(
  request: RankRequest,
  transport: RankTransport,
): Promise<RankResponse> {
  if (
    !ALLOWED.has(request.weight) ||
    Object.keys(request).join() !== 'weight'
  ) {
    return { refusal: { code: 'RANK_WEIGHT', path: 'weight' } };
  }
  generation += 1;
  const mine = generation;
  active = null;
  const reply = await transport({ weight: request.weight });
  if (mine !== generation) {
    return { refusal: { code: 'RANK_OBSOLETE', path: 'invocation' } };
  }
  if (reply.refusal) return reply;
  if (
    reply.computed !== true ||
    typeof reply.invocation !== 'string' ||
    reply.invocation.length === 0 ||
    !Array.isArray(reply.ordered_keys) ||
    reply.web_records === undefined ||
    reply.registry_input === undefined ||
    typeof reply.release_id !== 'string'
  ) {
    return { refusal: { code: 'RANK_RESPONSE', path: 'response' } };
  }
  if (release !== null && reply.release_id !== release && mine !== generation) {
    return { refusal: { code: 'RANK_OBSOLETE', path: 'release' } };
  }
  if (release !== null && reply.release_id !== release) {
    return { refusal: { code: 'RANK_OBSOLETE', path: 'release' } };
  }
  active = reply.invocation;
  release = reply.release_id;
  return reply;
}
