/**
 * Pause motion (DES-142): one shell-wide state. Every animation the shell
 * owns registers here and is paused or resumed with it; the root carries
 * data-motion so CSS cross-fades shorten under it (DES-51).
 */
export type OwnedAnimation = { pause: () => void; resume: () => void };

const owned = new Set<OwnedAnimation>();
let paused = false;

/** Registers a running animation; returns its release. */
export function ownAnimation(animation: OwnedAnimation): () => void {
  owned.add(animation);
  if (paused) animation.pause();
  return () => {
    owned.delete(animation);
  };
}

export function motionPaused(): boolean {
  return paused;
}

export function setMotionPaused(next: boolean): void {
  document.documentElement.dataset.motion = next ? 'reduced' : 'full';
  if (next === paused) return;
  paused = next;
  for (const animation of owned) {
    if (next) animation.pause();
    else animation.resume();
  }
}

/** The starting state honours the system's reduced-motion request. */
export function systemReducesMotion(): boolean {
  return (
    globalThis.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
  );
}
