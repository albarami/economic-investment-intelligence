import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';

import { App } from '../../src/app/App';

const DIGIT = /\p{Nd}/u;

describe('App', () => {
  it('renders an empty stage and brief with no fixture and no digit', () => {
    const markup = renderToStaticMarkup(createElement(App));
    expect(markup).toContain('data-state="asset-absent"');
    expect(markup).toContain('data-fragment="foundation_headline"');
    expect(markup).toContain('data-state="default"');
    expect(markup).not.toContain('data-fact-chip');
    expect(markup).not.toContain('SYN-E-');
    expect(markup).not.toContain('pending-native-review');
    const textOnly = markup.replace(/<[^>]*>/g, '');
    expect(DIGIT.test(textOnly)).toBe(false);
  });
});
