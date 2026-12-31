import { browserSuite } from '../browser-suite.mjs';

// A file of its own beside the opening runs, with an output folder of its own,
// for the reasons that stand in answer-width-browser.node-test.mjs.
browserSuite(
  'Published visits of museums and health centres',
  [
    'playwright.opening.config.ts',
    'audit/visits.spec.ts',
    '--output',
    '../.overnight/tmp/S4-visits-results',
  ],
  'opening_visits_proof_timeout',
);
