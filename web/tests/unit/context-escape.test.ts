// @vitest-environment jsdom
import { cleanup, fireEvent } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { contextInput } from '../fixtures/public-context';
import { card } from './context-card';

afterEach(cleanup);

it('F07 leaves Escape to the modal and keeps it out of the parent sheet', () => {
  const input = contextInput();
  input.facts[0]!.fact.provenance = 'suppressed';
  const root = card(input, 0, 'en');
  const dismiss = root.querySelector('.context-withheld dialog button');
  expect(dismiss, 'modal close control').not.toBeNull();
  const sheet = vi.fn();
  document.addEventListener('keydown', sheet);
  try {
    expect(fireEvent.keyDown(dismiss!, { key: 'Escape' })).toBe(true);
    expect(sheet).not.toHaveBeenCalled();
  } finally {
    document.removeEventListener('keydown', sheet);
  }
});
