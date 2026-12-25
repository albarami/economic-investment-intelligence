// @vitest-environment jsdom
import type { Locator, Page } from '@playwright/test';
import { afterEach, expect, it, vi } from 'vitest';
import { wheelMovesKey } from '../audit/wheel';

afterEach(() => {
  vi.unstubAllGlobals();
});

function sample() {
  const box = document.createElement('div');
  const wheels: number[][] = [];
  const starts: number[] = [];
  const ready: boolean[] = [];
  let evaluated = false;
  const settings = {
    evaluationDelay: 0,
    movementDelay: 0,
    scroll: true,
    bounce: false,
    target: box,
    pageScroll: 0,
  };
  const key = {
    boundingBox: () => new DOMRect(10, 20, 100, 100),
    async evaluate(fn: (node: Element) => unknown) {
      const result = await fn(box);
      if (!evaluated && settings.evaluationDelay) {
        await new Promise((done) => setTimeout(done, settings.evaluationDelay));
      }
      evaluated = true;
      return result;
    },
  } as unknown as Locator;

  function moveKey() {
    box.scrollTop = 48;
    box.dispatchEvent(new Event('scroll'));
    if (settings.bounce) {
      box.scrollTop = 0;
      box.dispatchEvent(new Event('scroll'));
    }
  }

  const page = {
    evaluate: (fn: () => unknown) => fn(),
    mouse: {
      move: vi.fn(),
      wheel(deltaX: number, deltaY: number) {
        wheels.push([deltaX, deltaY]);
        starts.push(box.scrollTop);
        ready.push(evaluated);
        settings.target.dispatchEvent(new WheelEvent('wheel', { deltaY }));
        vi.stubGlobal('scrollY', settings.pageScroll);
        if (settings.target !== box || !settings.scroll) return;
        if (settings.movementDelay) setTimeout(moveKey, settings.movementDelay);
        else moveKey();
      },
    },
  } as unknown as Page;
  const run = (timeout = 300) => wheelMovesKey(page, key, timeout);
  return { box, page, settings, wheels, starts, ready, run };
}

it('waits for a late key that moves after 1.5 seconds', async () => {
  const { settings, run, wheels } = sample();
  settings.movementDelay = 1500;
  await run(3500);
  expect(wheels).toEqual([[0, 48]]);
});

it('waits for the late first evaluation before sending the wheel', async () => {
  const { settings, run, wheels, ready } = sample();
  settings.evaluationDelay = 100;
  await run();
  expect(ready).toEqual([true]);
  expect(wheels).toEqual([[0, 48]]);
});

it('moves immediately with one wheel over the key', async () => {
  const { page, run, wheels } = sample();
  await run();
  expect(page.mouse.move).toHaveBeenCalledWith(16, 26);
  expect(wheels).toEqual([[0, 48]]);
});

it('remembers a movement that returned to zero before the poll', async () => {
  const { settings, run, wheels } = sample();
  settings.bounce = true;
  await run();
  expect(wheels).toEqual([[0, 48]]);
});

it('rejects a key that does not scroll after receiving one wheel', async () => {
  const { settings, run, wheels } = sample();
  settings.scroll = false;
  await expect(run()).rejects.toThrow('wheel reached the key');
  expect(wheels).toEqual([[0, 48]]);
});

it('distinguishes a wheel that landed elsewhere', async () => {
  const { settings, run, wheels } = sample();
  settings.target = document.createElement('div');
  await expect(run()).rejects.toThrow('wheel did not reach the key');
  expect(wheels).toEqual([[0, 48]]);
});

it('rejects a key that scrolls together with the page', async () => {
  const { settings, run } = sample();
  settings.pageScroll = 1;
  await expect(run()).rejects.toThrow('page scrollY');
});

it('resets a key starting at 40 before the wheel', async () => {
  const { box, run, starts, wheels } = sample();
  box.scrollTop = 40;
  await run();
  expect(starts).toEqual([0]);
  expect(wheels).toEqual([[0, 48]]);
});

it('rejects a key stuck at 40 before sending any wheel', async () => {
  const { box, run, wheels } = sample();
  Object.defineProperty(box, 'scrollTop', { get: () => 40, set: () => {} });
  await expect(run()).rejects.toThrow('key did not reset');
  expect(wheels).toEqual([]);
});

it('requires fresh movement on two calls in a row', async () => {
  const { settings, run, wheels } = sample();
  await run();
  expect(wheels).toEqual([[0, 48]]);
  settings.scroll = false;
  await expect(run()).rejects.toThrow('wheel reached the key');
  expect(wheels).toEqual([
    [0, 48],
    [0, 48],
  ]);
});
