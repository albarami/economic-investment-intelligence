/** Sun calculation stays in the pinned renderer; angles follow reference S22. */
import {
  AmbientLight,
  DirectionalLight,
  LightingEffect,
  WebMercatorViewport,
  _SunLight as SunLight,
  type Layer,
} from '@deck.gl/core';

import { BUILDINGS_LAYER, SHADOWS_LAYER } from './buildings3d';

export function lightPosition(
  direction: readonly number[],
): [number, number, number] {
  const [x = 0, y = 0, z = 0] = direction;
  const degrees = 180 / Math.PI;
  const azimuth = (Math.atan2(-x, -y) * degrees + 360) % 360;
  const polar = Math.acos(-z / Math.hypot(x, y, z)) * degrees;
  return [1, azimuth, polar];
}

/** Incoming light points upward when the sun is below the horizon. */
export function nightVisible(direction: readonly number[]): boolean {
  return (direction[2] ?? 0) > 0;
}

/** Whether the sun of a moment stands above the horizon of a place, degrees. */
export function sunAbove(
  timestamp: number,
  place: { longitude: number; latitude: number },
): boolean {
  const viewport = new WebMercatorViewport(place);
  const { direction } = new SunLight({ timestamp }).getProjectedLight({
    layer: { context: { viewport } } as unknown as Layer,
  });
  return !nightVisible(direction);
}

/**
 * The three values of the light on a building (decision 0225): an even light
 * that leaves no face black, a weak light from straight above that casts no
 * shadow and parts a roof from its walls, and a shadow that keeps three
 * quarters of the colour of a shaded face. Unitless intensities and alpha.
 */
export const EVEN_LIGHT = 1;
export const SKY_LIGHT = 0.5;
export const SHADOW_COLOUR: [number, number, number, number] = [0, 0, 0, 0.25];

function isBuilding(layer: Layer): boolean {
  return layer.id === BUILDINGS_LAYER || layer.id === SHADOWS_LAYER;
}

/**
 * The light of the clock. Only a building takes the even light, the light
 * from above and the shadow of the sun, and only a building is drawn into
 * that shadow: every other layer keeps the colour of its key and the sun
 * alone, as before. A sun below the horizon lights no building. The renderer
 * keeps its first lighting effect and hands it the props of each later one,
 * so the hour is read from the sun of the props and never from a field.
 */
export class ClockLightingEffect extends LightingEffect {
  /**
   * A press on the map asks the light too. deck.gl 9.4.1 leaves an effect
   * without this mark out of the pass that finds what lies under a press
   * (passes/pick-layers-pass), and while the sun casts a shadow every layer
   * needs what the effect hands it: without it the renderer draws no layer
   * in that pass, and nothing on the map can be chosen.
   */
  readonly useInPicking = true;

  private readonly even = new AmbientLight({
    color: [255, 255, 255],
    intensity: EVEN_LIGHT,
  });
  private readonly sky = new DirectionalLight({
    color: [255, 255, 255],
    intensity: SKY_LIGHT,
    direction: [0, 0, -1],
    _shadow: false,
  });

  constructor(sun: ClockLight) {
    super({ sun });
    this.shadowColor = [...SHADOW_COLOUR];
  }

  override preRender(options: Parameters<LightingEffect['preRender']>[0]) {
    // A press reads the shadow of the last drawn picture and draws no new one.
    if (options.isPicking) return;
    super.preRender({ ...options, layers: options.layers.filter(isBuilding) });
  }

  override getShaderModuleProps(
    layer: Layer,
    other: Parameters<LightingEffect['getShaderModuleProps']>[1],
  ) {
    const props = super.getShaderModuleProps(layer, other);
    if (!isBuilding(layer))
      return { ...props, shadow: { ...props.shadow, shadowEnabled: false } };
    const sunUp = (this.props.sun as ClockLight).up;
    const sun = sunUp ? (props.lighting.lights ?? []) : [];
    return {
      ...props,
      lighting: { ...props.lighting, lights: [this.even, ...sun, this.sky] },
    };
  }
}

export class ClockLight extends SunLight {
  constructor(
    timestamp: number,
    private readonly report: (direction: number[]) => void,
    shadow = false,
    /** Above the horizon; a sun below it lights no building. */
    readonly up = true,
  ) {
    // deck.gl's shadow is experimental (LightingEffect, DirectionalLight pages).
    super({ timestamp, _shadow: shadow });
  }
  override getProjectedLight(
    parameters: Parameters<SunLight['getProjectedLight']>[0],
  ) {
    const projected = super.getProjectedLight(parameters);
    this.report(projected.direction);
    return projected;
  }
}
