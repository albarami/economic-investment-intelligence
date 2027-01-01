import { browserSuite } from '../browser-suite.mjs';

// A file of its own beside the opening runs, with an output folder of its own,
// for the reasons that stand in answer-width-browser.node-test.mjs.
browserSuite(
  'Choose a place by name',
  [
    'playwright.opening.config.ts',
    'audit/choose-name.spec.ts',
    '--output',
    '../.overnight/tmp/S3-T39-choose-name-results',
  ],
  'opening_choose_name_proof_timeout',
);
