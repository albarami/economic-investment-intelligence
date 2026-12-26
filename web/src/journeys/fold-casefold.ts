/** Combined case-folding table for the matching fold. */

import { CASEFOLD_0 } from './fold-casefold-0';
import { CASEFOLD_1 } from './fold-casefold-1';
import { CASEFOLD_2 } from './fold-casefold-2';
import { CASEFOLD_3 } from './fold-casefold-3';

export const CASEFOLD: Record<string, string> = {
  ...CASEFOLD_0,
  ...CASEFOLD_1,
  ...CASEFOLD_2,
  ...CASEFOLD_3,
};
