/** Legend line samples. They differ by pattern, not by colour. */

export interface LineSample {
  classKey: 'public' | 'synthetic' | 'simulated' | 'suppressed';
  pattern: 'solid' | 'dotted' | 'dashed' | 'hatch-lock';
  colour: string;
  treatment: 'solid' | 'sample';
}

const SAMPLE_COLOUR = 'var(--eii-map-boundary)';

export function legendLineSamples(): readonly LineSample[] {
  return [
    {
      classKey: 'public',
      pattern: 'solid',
      colour: SAMPLE_COLOUR,
      treatment: 'solid',
    },
    {
      classKey: 'synthetic',
      pattern: 'dotted',
      colour: SAMPLE_COLOUR,
      treatment: 'sample',
    },
    {
      classKey: 'simulated',
      pattern: 'dashed',
      colour: SAMPLE_COLOUR,
      treatment: 'sample',
    },
    {
      classKey: 'suppressed',
      pattern: 'hatch-lock',
      colour: SAMPLE_COLOUR,
      treatment: 'sample',
    },
  ];
}
