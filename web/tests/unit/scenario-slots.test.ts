import { afterEach, expect, it } from 'vitest';
import {
  answerAccepted,
  scenarioClaimRefusal,
  catalogue,
  subjectAllows,
  type AnswerDraft,
} from '../../src/brief/catalogue';
import { completeInput, factId, registryFrom } from '../fixtures/facts';

const original = [...catalogue.claims];
afterEach(() => {
  catalogue.claims.splice(0, catalogue.claims.length, ...original);
});

it.each(['public', 'synthetic', 'simulated'] as const)(
  'scenario provenance %s stays Public only',
  (provenance) => {
    for (const metric of [
      'scenario_low',
      'scenario_middle',
      'scenario_high',
      'catchment_share_outlet',
      'catchment_share_competitors',
    ]) {
      expect(subjectAllows('scenario', provenance, metric)).toBe(
        provenance === 'public',
      );
    }
    expect(subjectAllows('scenario', provenance, 'people')).toBe(false);
  },
);

it.each([
  'valid',
  'claim',
  'subject',
  'section',
  'your_inputs',
  'scenario_not_forecast',
  'observed',
] as const)('requires the ruled scenario contract: %s', (plant) => {
  const claim = {
    key: 'scenario_outlet_share',
    subject: 'scenario',
    section: 'inferred',
    required_caveat_keys: ['your_inputs', 'scenario_not_forecast'],
    slots: [
      {
        name: 'share',
        metric_key: 'catchment_share_outlet',
        unit: 'percent',
        geography_role: 'user_scenario',
        period_rule: 'calendar_month',
        allowed_provenance: ['public'],
        breakdown: 'none',
      },
    ],
  };
  catalogue.claims.push(claim);
  const input = completeInput();
  input.facts[0]!.metricKey = 'catchment_share_outlet';
  input.facts[0]!.fact.unit = 'percent';
  input.facts[0]!.fact.geography = { kind: 'user_scenario' };
  input.facts[0]!.fact.evidence_status = 'inferred';
  const draft: AnswerDraft = {
    catalogueVersion: catalogue.version,
    accountingPassed: true,
    subject: 'scenario',
    componentKey: 'foundation_note',
    claimKey: 'scenario_outlet_share',
    props: [],
    directive: null,
    slots: [
      {
        name: 'share',
        factId: factId(0),
        metric: 'catchment_share_outlet',
        provenance: 'public',
      },
    ],
  };
  expect(answerAccepted(draft, registryFrom(input))).toBe(true);
  if (plant === 'claim') catalogue.claims.pop();
  if (plant === 'subject') claim.subject = 'area';
  if (plant === 'section') claim.section = 'observed';
  if (plant === 'your_inputs' || plant === 'scenario_not_forecast')
    claim.required_caveat_keys = claim.required_caveat_keys.filter(
      (key) => key !== plant,
    );
  if (plant === 'observed') input.facts[0]!.fact.evidence_status = 'observed';
  const expected =
    plant === 'valid'
      ? null
      : plant === 'observed'
        ? 'SCENARIO_EVIDENCE'
        : plant === 'your_inputs' || plant === 'scenario_not_forecast'
          ? 'SCENARIO_CAVEAT'
          : 'SCENARIO_CLAIM';
  expect(scenarioClaimRefusal(draft, registryFrom(input))).toBe(expected);
  expect(answerAccepted(draft, registryFrom(input))).toBe(plant === 'valid');
});
