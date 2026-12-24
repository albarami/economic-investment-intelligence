import { direction, type Language } from '../i18n';

/** The two names a found candidate carries. Either may be empty text. */
export interface TwoNames {
  readonly label_en: string;
  readonly label_ar: string;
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
