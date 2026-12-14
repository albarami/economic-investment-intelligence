// DES-15 applies the same thresholds in both themes, regardless of type size.
const TEXT_CONTRAST_FLOOR = 7;
const CAPTION_AND_MAP_LABEL_FLOOR = 4.5;
const REQUIRED_GRAPHIC_FLOOR = 3;

// DES-28 and DES-40: relative to the Arabic font size, not its Latin equivalent.
export const ARABIC_LINE_HEIGHT_FLOOR = 1.6;

const floors = {
  text: TEXT_CONTRAST_FLOOR,
  'text-2': TEXT_CONTRAST_FLOOR,
  'text-3': CAPTION_AND_MAP_LABEL_FLOOR,
  'map-label-1': CAPTION_AND_MAP_LABEL_FLOOR,
  'map-label-2': CAPTION_AND_MAP_LABEL_FLOOR,
  'required-graphic': REQUIRED_GRAPHIC_FLOOR,
};
export type ContrastRole = keyof typeof floors;

export function contrastFloor(role: unknown): number {
  if (typeof role !== 'string' || !Object.hasOwn(floors, role))
    throw new Error('contrast_role_unknown');
  return floors[role as ContrastRole];
}

export function meetsFloor(ratio: number, floor: number): boolean {
  return ratio >= floor;
}

function channels(color: string): number[] {
  if (color.startsWith('#'))
    return [1, 3, 5].map((i) => Number.parseInt(color.slice(i, i + 2), 16));
  return (color.match(/[\d.]+/g) ?? []).map(Number);
}

/** WCAG 2.2 relative luminance of an sRGB token or computed CSS colour. */
export function relativeLuminance(color: string, over?: string): number {
  const bytes = channels(color);
  const alpha = bytes[3] ?? 1;
  const backdrop = over && alpha < 1 ? channels(over) : null;
  const linear = bytes.slice(0, 3).map((value, i) => {
    const byte = backdrop ? value * alpha + backdrop[i]! * (1 - alpha) : value;
    const channel = byte / 255;
    return channel <= 0.04045
      ? channel / 12.92
      : ((channel + 0.055) / 1.055) ** 2.4;
  });
  return linear[0]! * 0.2126 + linear[1]! * 0.7152 + linear[2]! * 0.0722;
}

export function contrastRatio(foreground: string, background: string): number {
  const a = relativeLuminance(foreground, background);
  const b = relativeLuminance(background);
  return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
}
