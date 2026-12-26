import '../../../styles/answer-market.css';
import type { AnswerPart } from '../contract';
import { ImportsPart } from './Imports';
import { LicencesPart } from './Licences';
import { HotelsPart } from './Hotels';

export { marketBusinesses, marketChoice } from './choices';

export const imports: AnswerPart = {
  room: 'sheet',
  needs: [],
  Part: ImportsPart,
};
export const licences: AnswerPart = {
  room: 'column',
  needs: [],
  Part: LicencesPart,
};
export const hotels: AnswerPart = {
  room: 'column',
  needs: [],
  Part: HotelsPart,
};
export const marketParts = {
  imports_by_origin: imports,
  licences,
  hotel_season: hotels,
};
