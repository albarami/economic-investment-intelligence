import { browserSuite } from '../browser-suite.mjs';

// One synchronous proof, run the way the opening proofs are: the pixels of
// the buildings at midnight, midday and dusk (S3-T16, decision 0225).
browserSuite(
  'S3-T16 building pixels',
  ['playwright.buildings.config.ts'],
  'building_pixels_proof_timeout',
);
