/**
 * The page's own named list, asked and drawn one way. The picker of the area
 * scene and the search of the opening share the request, the order of the
 * answer, the names and the credits of the sources.
 */
import {
  createSameOriginFetch,
  postResolve,
  type ResolveAnswer,
  type ResolveCandidate,
} from '../api/areas';
import { ViewCredit } from '../facts/ViewCredit';
import type { SourceRow } from '../facts/types';
import type { Language } from '../i18n';
import { CandidateName, shownName } from './CandidateName';

type Kind = ResolveCandidate['kind'];
type OfKind<K extends Kind> = Extract<ResolveCandidate, { kind: K }>;

/** What the list offers for one text: its entries in the order of the answer. */
export interface Listed<C extends ResolveCandidate = ResolveCandidate> {
  readonly candidates: readonly C[];
  readonly sources: readonly SourceRow[];
}

/**
 * Asks the list once. The text goes in the body of this one request to the
 * page's own server and nowhere else. Null when the list has no entry of that
 * kind with a name, refuses the text, answers something unreadable or cannot
 * be reached; it never rejects.
 */
export async function findListed<K extends Kind>(
  query: string,
  language: Language,
  kind: K,
  client = createSameOriginFetch(),
): Promise<Listed<OfKind<K>> | null> {
  let answer: ResolveAnswer;
  try {
    answer = await postResolve({ text: query, lang: language, kind }, client);
  } catch {
    return null;
  }
  // A refusal has no envelope, and only an answer with entries has a payload.
  if (answer.kind !== 'envelope' || !answer.envelope.payload) return null;
  const { candidates: all, sources } = answer.envelope.payload;
  // A candidate with no name in either language is not offered.
  const candidates = all.filter(
    (item): item is OfKind<K> =>
      item.kind === kind && shownName(language, item) !== null,
  );
  if (!candidates.length) return null;
  return { candidates, sources };
}

/** The entries, each by its name, and then the credit of every source. */
export function ListedCandidates<C extends ResolveCandidate>({
  language,
  candidates,
  sources,
  onSelect,
}: Listed<C> & {
  language: Language;
  onSelect: (candidate: C) => void;
}) {
  return (
    <>
      <div className="picker-results">
        {candidates.map((candidate) => (
          <button
            type="button"
            key={candidate.key}
            data-candidate={candidate.key}
            onClick={() => onSelect(candidate)}
          >
            <CandidateName language={language} names={candidate} />
          </button>
        ))}
      </div>
      {sources.map((source) => (
        <ViewCredit key={source.sourceId} source={source} language={language} />
      ))}
    </>
  );
}
