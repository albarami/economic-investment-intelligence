import path from 'node:path';
import { defineConfig } from '@playwright/test';
process.env.PLAYWRIGHT_BROWSERS_PATH = path.resolve('../data/tools/playwright');
export default defineConfig({
  testDir: './tests',
  outputDir: '../.overnight/tmp/S3-T10-browser-results',
  testMatch: [
    'e2e/opening.spec.ts',
    'e2e/press.spec.ts',
    'audit/opening.spec.ts',
    'audit/map-size.spec.ts',
    'audit/sideways.spec.ts',
    'audit/choose-name.spec.ts',
    'audit/riders-sizes.spec.ts',
    'audit/visits.spec.ts',
  ],
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 30_000,
  reporter: 'list',
  use: {
    viewport: { width: 1440, height: 900 },
    deviceScaleFactor: 1,
    locale: 'en-QA',
    timezoneId: 'UTC',
    hasTouch: true,
    serviceWorkers: 'block',
    launchOptions: {
      args: [
        '--use-gl=angle',
        '--use-angle=swiftshader',
        '--enable-unsafe-swiftshader',
        // Software compositing: the GPU compositor on SwiftShader took about
        // 4 s per first capture at 3840x2160 on a four-core runner. WebGL
        // still draws through SwiftShader.
        '--disable-gpu-compositing',
      ],
    },
  },
  projects: [{ name: 'chromium', use: { browserName: 'chromium' } }],
});
