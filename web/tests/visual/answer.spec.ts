import { expect, test } from '@playwright/test';

const VIEWPORTS = [
  { width: 3840, height: 2160 },
  { width: 1920, height: 1080 },
  { width: 1440, height: 900 },
  { width: 1024, height: 768 },
] as const;

test('reduced motion drops the drawer entrance', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/tests/visual/index.html?lang=en&theme=dark');
  await page.locator('.brief [data-fact-chip]').click();
  const name = await page
    .getByRole('dialog')
    .evaluate((node) => getComputedStyle(node).animationName);
  expect(name).toBe('none');
});

test('nothing overflows at the four viewports', async ({ page }) => {
  for (const viewport of VIEWPORTS) {
    await page.setViewportSize({
      width: viewport.width,
      height: viewport.height,
    });
    for (const lang of ['en', 'ar'] as const) {
      for (const theme of ['dark', 'light'] as const) {
        await page.goto(`/tests/visual/index.html?lang=${lang}&theme=${theme}`);
        for (const drawer of ['closed', 'open'] as const) {
          if (drawer === 'open') {
            await page.locator('.brief [data-fact-chip]').click();
          }
          const overflow = await page.evaluate(
            () =>
              document.documentElement.scrollWidth >
              document.documentElement.clientWidth,
          );
          expect(overflow, `${viewport.width} ${lang} ${theme} ${drawer}`).toBe(
            false,
          );
          if (drawer === 'open') {
            await page.keyboard.press('Escape');
          }
        }
      }
    }
  }
});
