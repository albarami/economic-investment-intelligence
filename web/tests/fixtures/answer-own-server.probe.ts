import { test } from '@playwright/test';

test('the stand-in releases this probe only through its own stdout', () => {
  console.log('ANSWER_OWN_SERVER_PROBE_RAN');
});
