import { browserSuite } from '../browser-suite.mjs';

// A file of its own beside the opening runs, with an output folder of its own,
// for the reasons that stand in answer-width-browser.node-test.mjs.
browserSuite(
  'National transport and business size answers',
  [
    'playwright.opening.config.ts',
    'audit/riders-sizes.spec.ts',
    '--output',
    '../.overnight/tmp/S6-T03-national-answers-results',
  ],
  'opening_national_proof_timeout',
);
