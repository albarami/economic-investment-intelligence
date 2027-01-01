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
import type { NameList } from '../controls/NameOptions';
import { Publisher, ViewCredit } from '../facts/ViewCredit';
import type { SourceRow } from '../facts/types';
import { text, type Language } from '../i18n';
import { CandidateName, shareName, shownName } from './CandidateName';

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

function PlaceLine({
  language,
  candidate,
  candidates,
  sources,
}: Listed & { language: Language; candidate: ResolveCandidate }) {
  if (candidate.kind !== 'place') return null;
  const peers = candidates.filter(
    (other) =>
      other !== candidate &&
      other.kind === 'place' &&
      shareName(candidate, other),
  );
  if (!peers.length) return null;

  const kind = candidate.place_kind;
  const location =
    kind === 'municipality' || kind === 'zone' || kind === 'district'
      ? text(language, `draw.${kind}`)
      : candidate.within && (
          <CandidateName language={language} names={candidate.within} />
        );
  if (!location) return null;
  const publisherOf = (entry: ResolveCandidate) =>
    sources.find((source) => source.sourceId === entry.source_id)?.publisher;
  const publisher = publisherOf(candidate);
  const different = peers.some((other) => publisherOf(other) !== publisher);
  return (
    <>
      {' '}
      <span data-part="place-line">
        {location}
        {different && publisher && (
          <>
            {' · '}
            <Publisher language={language} name={publisher} />
          </>
        )}
      </span>
    </>
  );
}

type Choices<C extends ResolveCandidate> = Listed<C> & {
  language: Language;
  onSelect: (candidate: C) => void;
};

/** Both pickers use the same names, disambiguation lines, question and credits. */
export function listedNames<C extends ResolveCandidate>({
  language,
  candidates,
  sources,
  onSelect,
}: Choices<C>): NameList {
  return {
    confirmation: candidates.length ? (
      <p role="status" data-place-confirm="">
        {text(
          language,
          candidates.length === 1 ? 'atlas.confirmPlace' : 'atlas.whichPlace',
        )}
      </p>
    ) : undefined,
    options: candidates.map((candidate) => ({
      key: candidate.key,
      choose: () => onSelect(candidate),
      label: (
        <>
          <CandidateName language={language} names={candidate} />
          <PlaceLine
            language={language}
            candidate={candidate}
            candidates={candidates}
            sources={sources}
          />
        </>
      ),
    })),
    credits: (
      <>
        {sources.map((source) => (
          <ViewCredit
            key={source.sourceId}
            source={source}
            language={language}
          />
        ))}
      </>
    ),
  };
}

export function ListedCandidates<C extends ResolveCandidate>(
  props: Choices<C>,
) {
  const { confirmation, options, credits } = listedNames(props);
  return (
    <>
      {confirmation}
      <div className="picker-results">
        {options.map(({ key, label, choose }) => (
          <button type="button" key={key} data-candidate={key} onClick={choose}>
            {label}
          </button>
        ))}
      </div>
      {credits}
    </>
  );
}
