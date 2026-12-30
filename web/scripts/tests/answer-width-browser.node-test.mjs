import { browserSuite } from '../browser-suite.mjs';

// A file of its own, so that it runs in web-checks-2 and not after the four
// opening runs, which fill most of web-checks-3 on a hosted machine.
// It keeps an output folder of its own: Playwright empties that folder at each
// start, and the npm script test:checks runs two files at the same time.
browserSuite(
  'S3-T39 answer width and map return',
  [
    'playwright.opening.config.ts',
    'audit/sideways.spec.ts',
    '--output',
    '../.overnight/tmp/S3-T39-answer-width-results',
  ],
  'opening_sideways_proof_timeout',
);
