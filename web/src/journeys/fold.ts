/** Matching fold. Same steps as eii_core.text.normalise. */

import { CASEFOLD } from './fold-casefold';

const ALEF: Record<string, string> = {
  '\u0622': '\u0627',
  '\u0623': '\u0627',
  '\u0625': '\u0627',
  '\u0671': '\u0627',
};
const YAA = '\u0649';
const YAA_TARGET = '\u064a';
const TAA = '\u0629';
const TAA_TARGET = '\u0647';
const TATWEEL = '\u0640';
const DIACRITIC_START = 0x064b;
const DIACRITIC_END = 0x0652;
const SUPERSCRIPT_ALEF = '\u0670';

function casefold(text: string): string {
  let out = '';
  for (const character of text) {
    out += CASEFOLD[character] ?? character;
  }
  return out;
}

function diacritic(character: string): boolean {
  if (character === SUPERSCRIPT_ALEF) return true;
  const code = character.charCodeAt(0);
  return DIACRITIC_START <= code && code <= DIACRITIC_END;
}

/** Fold one text with the pack matching steps. */
export function fold(text: string): string {
  const folded = casefold(text.normalize('NFKC'));
  let out = '';
  for (const character of folded) {
    const alef = ALEF[character];
    if (alef !== undefined) {
      out += alef;
      continue;
    }
    if (character === YAA) {
      out += YAA_TARGET;
      continue;
    }
    if (character === TAA) {
      out += TAA_TARGET;
      continue;
    }
    if (character === TATWEEL || diacritic(character)) continue;
    out += character;
  }
  return out;
}
