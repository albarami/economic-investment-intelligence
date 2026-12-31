import { browserSuite } from '../browser-suite.mjs';

const config = 'playwright.opening.config.ts';
// Titles that hold the word en; the rest is split by the word dark.
const AUDIT_EN = 'en';
const AUDIT_DARK = 'dark';
const AUDIT_EN_WORD = `\\b${AUDIT_EN}\\b`;
const AUDIT_DARK_WORD = `\\b${AUDIT_DARK}\\b`;
const AUDIT_EN_OR_DARK = `\\b(${AUDIT_EN}|${AUDIT_DARK})\\b`;

// Keep the synchronous proofs in one file so --test-concurrency cannot overlap them.
browserSuite(
  'S3-T10 built opening audit en',
  [config, 'audit/opening.spec.ts', '--grep', AUDIT_EN_WORD],
  'opening_audit_en_proof_timeout',
);
browserSuite(
  'S3-T10 built opening audit rest dark',
  [
    config,
    'audit/opening.spec.ts',
    '--grep',
    AUDIT_DARK_WORD,
    '--grep-invert',
    AUDIT_EN_WORD,
  ],
  'opening_audit_rest_dark_proof_timeout',
);
browserSuite(
  'S3-T10 built opening audit rest others',
  [config, 'audit/opening.spec.ts', '--grep-invert', AUDIT_EN_OR_DARK],
  'opening_audit_rest_others_proof_timeout',
);
browserSuite(
  'S3-T10 built opening end-to-end',
  [config, 'e2e/opening.spec.ts'],
  'opening_e2e_proof_timeout',
);
browserSuite(
  'S3-T35 pressed places',
  [config, 'e2e/press.spec.ts'],
  'opening_press_proof_timeout',
);
browserSuite(
  'National transport and business size answers',
  [config, 'audit/riders-sizes.spec.ts'],
  'opening_national_proof_timeout',
);
