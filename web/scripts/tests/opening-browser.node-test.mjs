import { browserSuite } from '../browser-suite.mjs';

browserSuite(
  'S3-T10 built opening and audit browser proofs',
  'playwright.opening.config.ts',
  'opening_proof_timeout',
);
