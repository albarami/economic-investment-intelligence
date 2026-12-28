/**
 * What the opening, the answer page and its parts hand to each other. Types
 * only. A part imports from here and never from another part.
 */
import type { PublicLayerKey } from '../../api/public-layer';
import type { ComponentType } from 'react';
import type { FactRegistry } from '../../facts/registry';
import type { Language } from '../../i18n';
import type { AttributionSource } from '../../stage/layers/payload';
import type { BusinessTopic } from '../../atlas/business-path';
import type { MatchValues } from '../question-match';

/**
 * A question as the page understood it: closed keys and values, never the
 * words of the visitor. Every member can be changed by itself.
 */
export type Asked = {
  /** `question_key` of the closed list. */
  key: string;
  /** The plan that opened this turn. Back restores it with the question. */
  topic?: BusinessTopic;
  /** A retained choice, distinct from a correction inside this plan. */
  carriedBusiness?: MatchValues['business'];
  /** The closed values that the words named (decision 0261 item 4). */
  values: MatchValues;
  /** Keys of published districts, in the order that the visitor chose. */
  districts?: readonly string[];
  /** The accepted area of the page's own area state, by the identifier that
   * the server gave it. The identifier of a point holds its coordinates: it
   * stays in the memory of the page and travels only in the body of a request
   * to our own server. No attribute, text, address, storage, title, log or
   * error holds it. */
  areaId?: string;
  /** One key of the closed list of a part, such as a group of goods. */
  subject?: string;
  /** A published period key of the figures that are shown. */
  period?: string;
};

/** What the map shows for an answer, beside the outline of the accepted area.
 * An empty subject leaves a calm map. */
export type MapSubject = {
  /** Published district keys, in the order of the columns. */
  districts: readonly string[];
  listed: readonly ListedPoint[];
  /** The row that the visitor chose in the list or on the map. */
  selected: string | null;
  /** The credit of every drawn row; it stands in view with the map. */
  sources: readonly AttributionSource[];
};

export type ListedPoint = {
  id: string;
  /** Longitude and latitude, as the published row holds them. */
  position: readonly [number, number];
};

/** Every part of an answer has these properties and no others. */
export type AnswerPartProps = {
  asked: Asked;
  language: Language;
  /** One part of the question changed, or a next question was pressed. */
  onAsk: (next: Asked) => void;
  /** Opens the source of one figure, from the registry of its own read. */
  onOpen: (factId: string, registry: FactRegistry) => void;
  onMap: (subject: MapSubject | null) => void;
  /** The listed point that was pressed on the map, by its id. */
  picked: string | null;
  /** How many presses this turn has had: the same mark can be pressed again. */
  presses?: number;
};

/** `sheet` takes the page, `column` stands beside the map. */
export type AnswerRoom = 'sheet' | 'column';

/** What a part tells the answer page. The page holds the closed table from a
 * question key to one of these. */
export type AnswerPart = {
  room: AnswerRoom;
  layer?: PublicLayerKey;
  /** Without these the page asks for them, one at a time. */
  needs: readonly ('area' | 'districts')[];
  Part: ComponentType<AnswerPartProps>;
};
