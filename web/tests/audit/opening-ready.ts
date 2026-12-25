import type { Page } from '@playwright/test';

// Observe both startup signals on the same frame instead of backing off
// independently while the map and the two layers finish in parallel.
export async function waitForOpening(page: Page) {
  const ready =
    '.mounted-opening:not([data-loading]) .stage[data-state="ready"]';
  await page.waitForFunction(
    (selector) => !!document.querySelector(selector),
    ready,
  );
  await page.locator('.stage[data-state="ready"]').waitFor();
  await page.locator('.mounted-opening:not([data-loading])').waitFor();
}
