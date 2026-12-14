/**
 * WCAG 2.2 contrast ratio of two `#rrggbb` colours (document 11 DES-15).
 * Test support only: no displayed number comes from here.
 */
const HEX = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i;

function channel(byte: number): number {
  const unit = byte / 255;
  return unit <= 0.04045 ? unit / 12.92 : ((unit + 0.055) / 1.055) ** 2.4;
}

/** Relative luminance, unitless in [0, 1]. Refuses anything but `#rrggbb`. */
export function luminance(colour: string): number {
  const match = HEX.exec(colour);
  if (!match) throw new Error(`contrast_colour_not_hex: ${colour}`);
  const [red, green, blue] = match
    .slice(1)
    .map((pair) => channel(Number.parseInt(pair, 16)));
  return 0.2126 * red! + 0.7152 * green! + 0.0722 * blue!;
}

/** Contrast ratio, unitless in [1, 21]; the order of the two colours is free. */
export function contrastRatio(first: string, second: string): number {
  const a = luminance(first);
  const b = luminance(second);
  return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
}
