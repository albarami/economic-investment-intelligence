/**
 * The permitted use of a zone as the source words it. The release keeps the
 * published use fields as one JSON text, blanks and nulls included (document
 * 03, `pub_zoning`); a visitor reads the words and no field name.
 */
import type { Language } from '../../i18n';

export interface PublishedUse {
  value: string;
  /** The language the source publishes the words in, where it says so. */
  lang?: Language;
}

const WORDS = { en: 'LU_ENG', ar: 'LU_ARB' } as const;

export function permittedUse(
  published: string | undefined,
  language: Language,
): PublishedUse | null {
  const raw = published?.trim();
  if (!raw) return null;
  let fields: unknown;
  try {
    fields = JSON.parse(raw);
  } catch {
    return { value: raw };
  }
  if (Array.isArray(fields) && fields.length === 0) return null;
  if (typeof fields !== 'object' || fields === null || Array.isArray(fields))
    return { value: raw };
  const kept = Object.entries(fields).flatMap(([name, value]) =>
    typeof value === 'string' && value.trim() ? [[name, value.trim()]] : [],
  ) as [string, string][];
  const other = language === 'ar' ? 'en' : 'ar';
  for (const lang of [language, other] as const) {
    const words = kept.find(([name]) => name === WORDS[lang])?.[1];
    if (words) return { value: words, lang };
  }
  // No use in words: what else the source publishes, without its field names.
  return kept.length
    ? { value: kept.map(([, value]) => value).join(' · ') }
    : null;
}
