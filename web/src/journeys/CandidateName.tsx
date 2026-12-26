import { direction, type Language } from '../i18n';

/** The two names a found candidate carries. Either may be empty text. */
export interface TwoNames {
  readonly label_en: string;
  readonly label_ar: string;
}

/** Mirror eii_core.text for the returned labels only, never for a new search. */
function folded(label: string): string {
  return (
    label
      .normalize('NFKC')
      .toLowerCase()
      // Compare caseless forms, including multi-letter folds. Dotless i stays distinct.
      .replace(/[^ı]/gu, (letter) => letter.toUpperCase())
      .replace(/[آأإٱ]/gu, 'ا')
      .replace(/\u0640|[\u064b-\u0652]|\u0670/gu, '')
      .replace(/ى/gu, 'ي')
      .replace(/ة/gu, 'ه')
  );
}

export function shareName(left: TwoNames, right: TwoNames): boolean {
  return (['label_en', 'label_ar'] as const).some((field) => {
    const name = folded(left[field]);
    return name.trim() !== '' && name === folded(right[field]);
  });
}

/**
 * Which name a page of one language shows: its own first, and when that one is
 * empty the name in the other language, told apart by its language. Null when
 * the candidate has no name. No name is made, translated or borrowed here.
 */
export function shownName(
  page: Language,
  names: TwoNames,
): { readonly name: string; readonly language: Language } | null {
  const other: Language = page === 'ar' ? 'en' : 'ar';
  for (const language of [page, other]) {
    const name = language === 'ar' ? names.label_ar : names.label_en;
    if (name.trim() !== '') return { name, language };
  }
  return null;
}

/** Draws that name. One in the other language carries its own lang and dir. */
export function CandidateName({
  language,
  names,
}: {
  language: Language;
  names: TwoNames;
}) {
  const shown = shownName(language, names);
  if (shown === null) return null;
  return shown.language === language ? (
    <bdi>{shown.name}</bdi>
  ) : (
    <bdi lang={shown.language} dir={direction(shown.language)}>
      {shown.name}
    </bdi>
  );
}
