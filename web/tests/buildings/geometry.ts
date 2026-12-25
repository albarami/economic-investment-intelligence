/**
 * Invented geometry of the buildings scene: metres east and north of one
 * invented point. Shared by the page and by the spec, so a sample point and
 * the drawn block come from the same numbers. Nothing here is a real place.
 */
export const DAY = '2026-06-01';
export const ORIGIN: readonly [number, number] = [51.5, 25.3];
const METRES_PER_DEGREE = 111_320;

export function at(east: number, north: number): [number, number] {
  const shrink = Math.cos((ORIGIN[1] * Math.PI) / 180);
  return [
    ORIGIN[0] + east / (METRES_PER_DEGREE * shrink),
    ORIGIN[1] + north / METRES_PER_DEGREE,
  ];
}

export interface Block {
  key: string;
  east: number;
  north: number;
  width: number;
  depth: number;
  /** Metres; null is a footprint without a height, which stays flat. */
  height: number | null;
}

export interface View {
  centre: [number, number];
  zoom: number;
  pitch: number;
  bearing: number;
}

export function ring(block: Block): [number, number][] {
  const { east, north, width, depth } = block;
  return [
    at(east, north),
    at(east + width, north),
    at(east + width, north + depth),
    at(east, north + depth),
    at(east, north),
  ];
}

/** One isolated block for roof and walls, a tower with a low block in its shadow. */
export const HOUSE: Block = {
  key: 'SYN-B-1001',
  east: -100,
  north: 0,
  width: 60,
  depth: 60,
  height: 40,
};
export const TOWER: Block = {
  key: 'SYN-B-1002',
  east: 20,
  north: 0,
  width: 40,
  depth: 40,
  height: 200,
};
export const SHADED: Block = {
  key: 'SYN-B-1003',
  east: 62,
  north: 0,
  width: 40,
  depth: 40,
  height: 10,
};
export const FLAT: Block = {
  key: 'SYN-B-1004',
  east: -100,
  north: -100,
  width: 60,
  depth: 50,
  height: null,
};
/** Four kilometres east: outside every view of the first blocks. */
export const FAR: Block = {
  key: 'SYN-B-1005',
  east: 4000,
  north: 0,
  width: 60,
  depth: 60,
  height: 30,
};

/**
 * A low wide block over one invented address, south-east of the first blocks:
 * clear of every view and shadow that reads them.
 */
export const COVERED: Block = {
  key: 'SYN-B-1006',
  east: 300,
  north: -300,
  width: 80,
  depth: 80,
  height: 12,
};
/** The invented address on the ground under the middle of that roof. */
export const ADDRESS: [number, number, number] = [...at(340, -260), 0];
/** Close to the ground and tilted, with the address in the middle. */
export const NEAR_ADDRESS: View = {
  centre: at(340, -260),
  zoom: 17,
  pitch: 50,
  bearing: 20,
};

export const ZONE_CLASSES = [
  'band_low',
  'band_mid_low',
  'band_mid',
  'band_mid_high',
  'band_high',
] as const;
const ZONE_SIZE = 80;
const ZONE_NORTH = 300;

export interface Zone {
  id: string;
  classId: (typeof ZONE_CLASSES)[number];
  ring: [number, number][];
  /** A tower on the zone, whose shadow falls on the sample by day and at dusk. */
  tower: Block;
  /** A low block on the zone, for the roof read over the colour of the zone. */
  low: Block;
  /** Ground of the zone ten metres east of the tower. */
  sample: [number, number, number];
}

export const ZONES: Zone[] = ZONE_CLASSES.map((classId, index) => {
  const east = -200 + ZONE_SIZE * index;
  const tower: Block = {
    key: `SYN-B-11${index}1`,
    east: east + 10,
    north: ZONE_NORTH + 20,
    width: 20,
    depth: 20,
    height: 150,
  };
  return {
    id: `SYN-Z-${index + 1}`,
    classId,
    ring: ring({
      key: '',
      east,
      north: ZONE_NORTH,
      width: ZONE_SIZE,
      depth: ZONE_SIZE,
      height: null,
    }),
    tower,
    low: {
      key: `SYN-B-12${index}1`,
      east: east + 45,
      north: ZONE_NORTH + 50,
      width: 25,
      depth: 25,
      height: 6,
    },
    sample: [...at(east + 40, ZONE_NORTH + 32), 0],
  };
});

export const BLOCKS: Block[] = [
  HOUSE,
  TOWER,
  SHADED,
  FLAT,
  FAR,
  COVERED,
  ...ZONES.flatMap((zone) => [zone.tower, zone.low]),
];

export function heightRow(block: Block) {
  return {
    building_key: block.key,
    footprint: [ring(block)],
    height_m: block.height === null ? null : block.height.toFixed(2),
    height_source: block.height === null ? 'none' : 'recorded',
  };
}

export function roofOf(block: Block): [number, number, number] {
  return [
    ...at(block.east + block.width / 2, block.north + block.depth / 2),
    block.height ?? 0,
  ];
}

/** The middle of the west or the east wall, at half the height. */
export function wallOf(
  block: Block,
  side: 'west' | 'east',
): [number, number, number] {
  const east = side === 'west' ? block.east : block.east + block.width;
  return [...at(east, block.north + block.depth / 2), (block.height ?? 0) / 2];
}

/** The street of the first blocks seen from the south-west or the south-east. */
export function street(bearing: number): View {
  return { centre: at(0, -10), zoom: 16, pitch: 45, bearing };
}
export const ZONE_VIEW: View = {
  centre: at(0, ZONE_NORTH + 45),
  zoom: 16,
  pitch: 30,
  bearing: 0,
};
export function above(block: Block, zoom: number): View {
  return {
    centre: at(block.east + block.width / 2, block.north + block.depth / 2),
    zoom,
    pitch: 0,
    bearing: 0,
  };
}

/**
 * Twenty thousand invented blocks for the time of the first drawing: a tenth
 * around the invented point, the rest twenty kilometres east of it.
 */
export function manyRows(count = 20_000): ReturnType<typeof heightRow>[] {
  const near = count / 10;
  return Array.from({ length: count }, (_, index) => {
    const inView = index < near;
    const place = inView ? index : index - near;
    const columns = inView ? 50 : 150;
    return heightRow({
      key: `SYN-B-${String(20_000 + index)}`,
      east: (inView ? -1000 : 20_000) + 40 * (place % columns),
      north: -800 + 40 * Math.floor(place / columns),
      width: 20,
      depth: 20,
      height: 9 + (index % 7) * 6,
    });
  });
}
