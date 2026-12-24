import path from 'node:path';
import { defineConfig } from '@playwright/test';
process.env.PLAYWRIGHT_BROWSERS_PATH = path.resolve('../data/tools/playwright');
export default defineConfig({
  testDir: './tests/buildings',
  outputDir: '../.overnight/tmp/S3-T16-buildings-results',
  // The time of the first drawing is a measurement taken on request; the
  // suite of `npm run test:checks` is the pixel spec alone.
  testMatch: process.env.EII_BUILDINGS_FIRST_DRAWING
    ? 'first-drawing.spec.ts'
    : 'pixels.spec.ts',
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 60_000,
  reporter: 'list',
  use: {
    viewport: { width: 1440, height: 900 },
    deviceScaleFactor: 1,
    locale: 'en-QA',
    timezoneId: 'UTC',
    serviceWorkers: 'block',
    launchOptions: {
      args: [
        '--use-gl=angle',
        '--use-angle=swiftshader',
        '--enable-unsafe-swiftshader',
        // Software compositing, as in the opening suite; WebGL still draws
        // through SwiftShader.
        '--disable-gpu-compositing',
      ],
    },
  },
  projects: [{ name: 'chromium', use: { browserName: 'chromium' } }],
});
