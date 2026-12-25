import { fileURLToPath } from 'node:url';
import { defineConfig } from '@playwright/test';
import answer from '../../playwright.answer.config';

const standIn = fileURLToPath(
  new URL('./answer-own-server-stand-in.mjs', import.meta.url),
);

export default defineConfig({
  ...answer,
  testDir: '.',
  testMatch: 'answer-own-server.probe.ts',
  webServer: {
    ...answer.webServer,
    command: `${process.execPath} ${standIn}`,
  },
});
