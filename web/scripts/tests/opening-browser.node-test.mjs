import { browserSuite } from '../browser-suite.mjs';

const config = 'playwright.opening.config.ts';

// Keep both synchronous proofs in one file so --test-concurrency cannot overlap them.
browserSuite(
  'S3-T10 built opening audit',
  [config, 'audit/opening.spec.ts'],
  'opening_audit_proof_timeout',
);
browserSuite(
  'S3-T10 built opening end-to-end',
  [config, 'e2e/opening.spec.ts'],
  'opening_e2e_proof_timeout',
);
