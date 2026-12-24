import type { Map as LibreMap } from 'maplibre-gl';

interface Place {
  lng: number;
  lat: number;
}

/** The quarter turns, each as its cosine and sine. */
const TURNS = [
  [1, 0],
  [0, 1],
  [-1, 0],
  [0, -1],
] as const;
/** How far away the viewer of a leaning map is, in pixels. */
const VIEWER = 552;

/**
 * The two ways of a projection that belong together, with the middle of the
 * map at 320, 240. There one pixel is a thousandth of a degree. With `turned`
 * the map is turned by so many quarters and leans back: what lies further up
 * the screen is further away, and what lies far below is behind the viewer.
 */
export function projectionOver(centre: () => Place, turned?: 0 | 1 | 2 | 3) {
  const [cos, sin] = TURNS[turned ?? 0];
  const depth = turned === undefined ? 0 : 1 / VIEWER;
  return {
    getCenter: centre,
    getZoom: () => 15,
    project: (at: [number, number] | Place) => {
      const [lng, lat] = Array.isArray(at) ? at : [at.lng, at.lat];
      const east = (lng - centre().lng) * 1000;
      const north = (lat - centre().lat) * 1000;
      const up = sin * east + cos * north;
      const away = 1 + up * depth;
      return {
        x: 320 + (cos * east - sin * north) / away,
        y: 240 - up / away,
      };
    },
    unproject: ([x, y]: [number, number]) => {
      const up = (240 - y) / (1 - (240 - y) * depth);
      const right = (x - 320) * (1 + up * depth);
      return {
        lng: centre().lng + (cos * right + sin * up) / 1000,
        lat: centre().lat + (cos * up - sin * right) / 1000,
      };
    },
  } as unknown as LibreMap;
}
