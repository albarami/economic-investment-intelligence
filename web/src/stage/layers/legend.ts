/** Backend provenance patterns are distinct from the audience legend. */

interface ProvenancePattern {
  classKey: 'public' | 'synthetic' | 'simulated' | 'suppressed';
  pattern: 'solid' | 'dotted' | 'dashed' | 'hatch-lock';
  colour: string;
  treatment: 'solid' | 'sample';
}

const SAMPLE_COLOUR = 'var(--eii-map-boundary)';

export interface LineSample {
  stateKey: 'withheld';
  pattern: 'hatch-lock';
  colour: string;
  treatment: 'sample';
}

export function legendLineSamples(): readonly LineSample[] {
  return [
    {
      stateKey: 'withheld',
      pattern: 'hatch-lock',
      colour: SAMPLE_COLOUR,
      treatment: 'sample',
    },
  ];
}

/** @internal For checking the backend class mapping only. */
export function provenanceLinePatterns(): readonly ProvenancePattern[] {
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
