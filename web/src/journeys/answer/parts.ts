/**
 * The one closed table from a question key to the part that answers it. A
 * joiner adds one line for each key. A key without a line shows the sentence
 * of the list.
 */
import { layers } from '../../atlas/bindings';
import { LayerAnswer } from '../../atlas/LayerAnswer';
import type { ComponentType } from 'react';

import generated from '../map-questions.generated.json' with { type: 'json' };
import type { AnswerPart, AnswerPartProps, AnswerRoom } from './contract';
import { served } from './questions';
import { marketParts } from './market';
import { ChangesPart } from './market/Changes';
import { ResidentsPart } from './market/Residents';
import { PayPart } from './market/Pay';
import { RidersPart } from './market/Riders';
import { SizesPart } from './market/Sizes';
import { VisitsPart } from './market/Visits';
import { DistrictChoices, placeParts } from './places';
import { SentencePart } from './SentencePart';

export type PartTable = Readonly<Record<string, AnswerPart>>;

const SENTENCE: AnswerPart = { room: 'column', needs: [], Part: SentencePart };

/** Every question that is not served ends in its sentence. */
const SENTENCES: PartTable = Object.fromEntries(
  generated.questions
    .filter((row) => row.state !== 'served')
    .map((row) => [row.question_key, SENTENCE]),
);

const MAPS: PartTable = Object.fromEntries(
  Object.entries(layers).map(([key, layer]) => [
    key,
    {
      room: 'column',
      needs: [],
      layer,
      Part: LayerAnswer,
    } satisfies AnswerPart,
  ]),
);

export const PARTS: PartTable = {
  ...SENTENCES,
  ...placeParts,
  ...marketParts,
  licences_issued_cancelled: { room: 'sheet', needs: [], Part: ChangesPart },
  municipality_ages: { room: 'sheet', needs: [], Part: ResidentsPart },
  national_pay: { room: 'sheet', needs: [], Part: PayPart },
  transit_users: { room: 'sheet', needs: [], Part: RidersPart },
  activity_profile: { room: 'sheet', needs: [], Part: SizesPart },
  venue_visits: { room: 'sheet', needs: [], Part: VisitsPart },
  ...MAPS,
};

/** What offers the published districts to choose from. */
export const DISTRICT_CHOICES: ComponentType<AnswerPartProps> | null =
  DistrictChoices;

export function partOf(table: PartTable, key: string): AnswerPart | null {
  return Object.hasOwn(table, key) ? (table[key] as AnswerPart) : null;
}

/** A served question with its own part; the opening hands only these over. A
 * question that is not served keeps its sentence beside the field. */
export function hasAnswer(table: PartTable, key: string): boolean {
  return (
    (served(key) ||
      key === 'districts_residents' ||
      key === 'districts_listed') &&
    partOf(table, key) !== null
  );
}

/** The room of a turn: the sheet, until the visitor brings the map forward. */
export function roomOf(
  table: PartTable,
  key: string,
  mapForward: boolean,
): AnswerRoom {
  return partOf(table, key)?.room === 'sheet' && !mapForward
    ? 'sheet'
    : 'column';
}
