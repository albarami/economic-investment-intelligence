import '../../../styles/answer-places.css';
import type { AnswerPart } from '../contract';
import { Nearby, CompareListings, CompareResidents } from './Answers';

export { DistrictChoices } from './DistrictChoices';
export { placeKind } from './Kind';

export const listedNear: AnswerPart = {
  room: 'column',
  needs: ['area'],
  Part: Nearby,
};
export const districtsListed: AnswerPart = {
  room: 'column',
  needs: ['districts'],
  Part: CompareListings,
};
export const districtsResidents: AnswerPart = {
  room: 'column',
  needs: ['districts'],
  Part: CompareResidents,
};

/** The latter two are explicit follow-up turns. Neither claims ages or a ratio. */
export const placeParts = {
  places_nearby: listedNear,
  districts_listed: districtsListed,
  districts_residents: districtsResidents,
} as const;
