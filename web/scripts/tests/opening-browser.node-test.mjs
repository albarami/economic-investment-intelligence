import { browserSuite } from '../browser-suite.mjs';

const config = 'playwright.opening.config.ts';
const audit = [config, 'audit/opening.spec.ts'];
// Split each group by the width in the title. Unsized cases go with the smaller windows.
const EN = '\\ben\\b';
const WIDE = '\\b\\d{4}x\\d';

// Keep the synchronous proofs in one file so --test-concurrency cannot overlap them.
browserSuite(
  'S3-T10 built opening audit en wide',
  [...audit, '--grep', EN, '--grep-invert', `^(?!.*${WIDE})`],
  'opening_audit_en_wide_proof_timeout',
);
browserSuite(
  'S3-T10 built opening audit en other',
  [...audit, '--grep', EN, '--grep-invert', WIDE],
  'opening_audit_en_other_proof_timeout',
);
browserSuite(
  'S3-T10 built opening audit rest wide',
  [...audit, '--grep', WIDE, '--grep-invert', EN],
  'opening_audit_rest_wide_proof_timeout',
);
browserSuite(
  'S3-T10 built opening audit rest other',
  [...audit, '--grep-invert', `${EN}|${WIDE}`],
  'opening_audit_rest_other_proof_timeout',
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
