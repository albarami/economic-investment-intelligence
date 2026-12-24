import { text, type Language } from '../../i18n';
import type { OpeningPoint } from './opening';
import { openingKind } from './published-name';
import { nameMark, pageName, SegmentText } from './Segments';

/**
 * The name of a place of the opening, as a heading or as one hit of the
 * search. Without a name on this page the kind of the place stands instead.
 */
export function PointName({
  as: Tag,
  point: { key, feature },
  language,
}: {
  as: 'h2' | 'bdi';
  point: OpeningPoint;
  language: Language;
}) {
  const name = pageName(language, feature.name_segments, feature.name_ar);
  if (!name) return <Tag>{text(language, openingKind(key))}</Tag>;
  return (
    <Tag {...nameMark(language, feature.name_ar)}>
      <SegmentText language={language} segments={name} />
    </Tag>
  );
}
