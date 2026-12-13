import type { Page } from '@playwright/test';
import { auditReport } from '../audit/opening-audit';

// jsdom resolves CSS colours but has no layout or visibility engine.
export function auditSample(css: string, lang = 'en') {
  const dir = lang === 'ar' ? 'rtl' : 'ltr';
  document.documentElement.lang = lang;
  document.body.innerHTML = `<div class="shell" dir="${dir}"><div class="stage" dir="ltr"></div><button>Test</button></div>`;
  const button = document.querySelector('button')!;
  button.style.cssText = css;
  button.checkVisibility = () => true;
  button.getBoundingClientRect = () => new DOMRect(0, 0, 44, 44);
  const page = {
    evaluate: (fn: (input: unknown) => unknown, input: unknown) => fn(input),
  } as Page;
  return auditReport(page, {
    name: 'sample',
    critical: 'button',
    clipped: 'button',
    contrast: 'button',
    controls: 'button',
  });
}
