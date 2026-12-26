/**
 * What the opening, the answer page and its parts hand to each other. Types
 * only. A part imports from here and never from another part.
 */
import type { FactRegistry } from '../../facts/registry';
import type { Language } from '../../i18n';
import type { MatchValues } from '../question-match';

/**
 * A question as the page understood it: closed keys and values, never the
 * words of the visitor. Every member can be changed by itself.
 */
export type Asked = {
  /** `question_key` of the closed list. */
  key: string;
  /** The closed values that the words named (decision 0261 item 4). */
  values: MatchValues;
  /** Keys of published districts, in the order that the visitor chose. */
  districts?: readonly string[];
  /** The accepted area of the page's own area state. No coordinate. */
  areaId?: string;
  /** One key of the closed list of a part, such as a group of goods. */
  subject?: string;
  /** A published period key of the figures that are shown. */
  period?: string;
};

/** What the map shows for an answer. `null` leaves a calm map. */
export type MapSubject =
  | { kind: 'listed'; category: string; features: readonly ListedPoint[] }
  | { kind: 'districts'; keys: readonly string[] };

export type ListedPoint = {
  id: string;
  /** Longitude and latitude, as the published row holds them. */
  position: readonly [number, number];
};

/** Every part of an answer has these properties and no others. */
export type AnswerPartProps = {
  asked: Asked;
  language: Language;
  /** The map takes the page back when a part gives its room up. */
  onAsk: (next: Asked) => void;
  /** Opens the source of one figure, from the registry of its own read. */
  onOpen: (factId: string, registry: FactRegistry) => void;
  onMap: (subject: MapSubject | null) => void;
};

/** `sheet` takes the page, `column` stands beside the map. */
export type AnswerRoom = 'sheet' | 'column';
