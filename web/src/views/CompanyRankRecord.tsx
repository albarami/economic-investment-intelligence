/** Application-only record of register_company_list. All figures are Fact chips. */
import { Fragment, useEffect, useState } from 'react';

import {
  catalogue,
  companyRecordRefusal,
  computedRecordRefusal,
  computedRecordTemplate,
  recordTemplate,
  type CompanyRankRecord as RecordBindings,
} from '../brief/catalogue';
import { FactChip } from '../facts/FactChip';
import { createRegistry, type FactRegistry } from '../facts/registry';
import type { RegistryInput } from '../facts/types';
import { direction, type Language } from '../i18n';
import {
  submitCompanyRank,
  type DriveWeight,
  type RankResponse,
  type RankTransport,
} from './companyRankAction';

function chipOf(
  factId: string,
  registry: FactRegistry,
  language: Language,
  onOpen: (factId: string) => void,
) {
  return (
    <FactChip
      variant="value"
      size="inline"
      factId={factId}
      registry={registry}
      language={language}
      onOpen={onOpen}
    />
  );
}

function WeightGroup({
  language,
  weight,
  onWeight,
}: {
  language: Language;
  weight: DriveWeight;
  onWeight: (weight: DriveWeight) => void;
}) {
  return (
    <fieldset>
      <legend>
        {language === 'ar'
          ? 'وزن زمن القيادة في حركة حرة (تقديري)'
          : 'Free-flow drive-time weight (judgement)'}
      </legend>
      <label>
        <input
          type="radio"
          name="drive-weight"
          value="standard"
          checked={weight === 'standard'}
          onChange={() => onWeight('standard')}
        />
        {language === 'ar' ? 'عادي' : 'Standard'}
      </label>
      <label>
        <input
          type="radio"
          name="drive-weight"
          value="reduced"
          checked={weight === 'reduced'}
          onChange={() => onWeight('reduced')}
          onClick={() => onWeight('reduced')}
        />
        {language === 'ar' ? 'مخفّض' : 'Reduced'}
      </label>
    </fieldset>
  );
}

export function CompanyRankRecord({
  record,
  registry,
  language,
  onOpen,
}: {
  record: RecordBindings;
  registry: FactRegistry;
  language: Language;
  onOpen: (factId: string) => void;
}) {
  const [weight, setWeight] = useState<DriveWeight>('standard');
  if (companyRecordRefusal(record, registry) !== null) return null;
  const templates = ['firm_fit_rank', 'rank_stability'] as const;
  if (templates.some((key) => recordTemplate(key, language) === null))
    return null;
  const chip = (factId: string) => chipOf(factId, registry, language, onOpen);
  return (
    <div
      data-component="register_company_list"
      data-catalogue={catalogue.version}
      lang={language}
      dir={direction(language)}
    >
      <WeightGroup language={language} weight={weight} onWeight={setWeight} />
      {templates.map((key) => (
        <p key={key} data-template={key}>
          {recordTemplate(key, language)!
            .split(/(\{[a-z][a-z0-9_]*\})/)
            .map((part, index) => {
              const name = part.startsWith('{') ? part.slice(1, -1) : null;
              const slot =
                name === null
                  ? null
                  : record[key].find((bound) => bound.name === name);
              return (
                <Fragment key={index}>
                  {slot ? chip(slot.factId) : part}
                </Fragment>
              );
            })}
        </p>
      ))}
      {record.criteria.map((criterion) => (
        <p key={criterion.valueId} data-part="criterion">
          {chip(criterion.valueId)} {chip(criterion.weightId)}
        </p>
      ))}
    </div>
  );
}

function asRecord(value: unknown): RecordBindings | null {
  if (value === null || typeof value !== 'object') return null;
  const row = value as RecordBindings;
  if (!row.firm_fit_rank || !row.rank_stability || !row.criteria) return null;
  return row;
}

function asRegistry(value: unknown): FactRegistry | null {
  if (value === null || typeof value !== 'object') return null;
  const input = value as RegistryInput;
  if (!input.facts || !input.releases || !input.tables || !input.lineages)
    return null;
  return createRegistry(input);
}

export function CompanyRankList({
  language,
  theme = 'light',
  transport,
  onOpen,
  record,
  registry,
}: {
  language: Language;
  theme?: 'light' | 'dark';
  transport?: RankTransport;
  onOpen: (factId: string) => void;
  record?: RecordBindings;
  registry?: FactRegistry;
  fixture?: string;
}) {
  const [weight, setWeight] = useState<DriveWeight>('standard');
  const [heldWeight, setHeldWeight] = useState<DriveWeight | null>(null);
  const [heldReply, setHeldReply] = useState<RankResponse | null>(null);
  const [heldRefusal, setHeldRefusal] = useState<string | null>(null);
  const injected = record !== undefined || registry !== undefined;

  useEffect(() => {
    if (injected || transport === undefined) return;
    let live = true;
    void submitCompanyRank({ weight }, transport).then((next) => {
      if (next.refusal?.code === 'RANK_OBSOLETE') {
        setHeldWeight(weight);
        setHeldRefusal('RANK_OBSOLETE');
        setHeldReply(null);
        return;
      }
      if (!live) return;
      setHeldWeight(weight);
      if (next.refusal) {
        setHeldRefusal(next.refusal.code);
        setHeldReply(null);
        return;
      }
      setHeldRefusal(null);
      setHeldReply(next);
    });
    return () => {
      live = false;
    };
  }, [injected, transport, weight]);

  const current = heldWeight === weight;
  const reply = current ? heldReply : null;
  const refusal =
    heldRefusal === 'RANK_OBSOLETE'
      ? 'RANK_OBSOLETE'
      : current
        ? heldRefusal
        : null;

  if (injected) {
    return (
      <div
        data-component="register_company_list"
        data-refusal="RANK_UNCOMPUTED"
        data-theme={theme}
        lang={language}
        dir={direction(language)}
      />
    );
  }

  const registryReady = reply ? asRegistry(reply.registry_input) : null;
  const rows =
    reply && registryReady
      ? (reply.ordered_keys ?? []).map((key) => {
          const bound = asRecord(reply.web_records?.[key]);
          const code =
            bound === null
              ? 'RANK_RESPONSE'
              : computedRecordRefusal(bound, registryReady, language);
          return { key, bound, code };
        })
      : [];
  const rowRefusal = rows.find((row) => row.code !== null)?.code ?? null;
  const shownRefusal = refusal ?? rowRefusal;
  const ready =
    reply !== null &&
    registryReady !== null &&
    shownRefusal === null &&
    rows.length > 0;

  return (
    <div
      data-component="register_company_list"
      data-catalogue={catalogue.version}
      data-theme={theme}
      data-invocation={ready ? reply?.invocation : undefined}
      data-refusal={shownRefusal ?? undefined}
      lang={language}
      dir={direction(language)}
    >
      <WeightGroup language={language} weight={weight} onWeight={setWeight} />
      <p data-part="direction">
        {language === 'ar' ? 'الأقصر زمنًا أولًا' : 'Shorter time first'}
      </p>
      <p data-part="weight-note">
        {language === 'ar'
          ? 'تغيير الوزن الوحيد لا يغيّر الترتيب.'
          : 'Changing the only weight leaves the order unchanged.'}
      </p>
      {ready && registryReady && reply
        ? rows.map((row) => {
            const bound = row.bound!;
            const criterion = bound.criteria[0]!;
            return (
              <article key={row.key} data-company={row.key}>
                {(['firm_fit_rank', 'rank_stability'] as const).map((key) => (
                  <p key={key} data-template={key}>
                    {computedRecordTemplate(key, language)
                      .split(/(\{[a-z][a-z0-9_]*\})/)
                      .map((part, index) => {
                        const name = part.startsWith('{')
                          ? part.slice(1, -1)
                          : null;
                        const slot =
                          name === null
                            ? null
                            : bound[key].find((item) => item.name === name);
                        return (
                          <Fragment key={index}>
                            {slot ? (
                              <span data-role={slot.name}>
                                {chipOf(
                                  slot.factId,
                                  registryReady,
                                  language,
                                  onOpen,
                                )}
                              </span>
                            ) : (
                              part
                            )}
                          </Fragment>
                        );
                      })}
                  </p>
                ))}
                <p data-part="criterion">
                  <span data-role="route">
                    {chipOf(criterion.valueId, registryReady, language, onOpen)}
                  </span>{' '}
                  <span data-role="weight">
                    {chipOf(
                      criterion.weightId,
                      registryReady,
                      language,
                      onOpen,
                    )}
                  </span>
                </p>
              </article>
            );
          })
        : null}
      {ready && reply?.cohort ? (
        <section data-part="cohort" data-section="observed">
          <p>
            {language === 'ar'
              ? 'سياق المجموعة العامة'
              : 'Public cohort context'}
          </p>
          {(
            [
              ['share', reply.cohort.share_id],
              ['numerator', reply.cohort.numerator_id],
              ['denominator', reply.cohort.denominator_id],
              ['period', reply.cohort.period_id],
            ] as const
          ).map(([role, identity]) =>
            typeof identity === 'string' && registryReady ? (
              <span key={role} data-role={role}>
                {chipOf(identity, registryReady, language, onOpen)}
              </span>
            ) : null,
          )}
        </section>
      ) : null}
      <p aria-live="polite">
        {ready
          ? language === 'ar'
            ? 'اكتملت القائمة.'
            : 'The list is complete.'
          : ''}
      </p>
    </div>
  );
}
