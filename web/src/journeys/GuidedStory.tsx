/**
 * The Guided story's own start (S3-T10): a step header that walks the Public
 * scenes this shell provides and ends at the answer. Position is carried by
 * the ordered list and aria-current, so no numeral is drawn (rule 23); the
 * marker is suppressed in CSS and role="list" keeps the list semantics that
 * WebKit drops from an unmarked list. Each step brings forward the existing
 * control of its scene (showGuidedStep).
 */
import { text, type Language } from '../i18n';

/** Scenes the mounted Public shell provides; no later-slice scene is a step. */
const PROVIDED = ['place', 'area', 'activity', 'layers', 'answer'] as const;
type Provided = (typeof PROVIDED)[number];

export type GuidedStep = { key: string };

/** Refuses a step whose scene this shell does not provide (no dead step). */
export function guidedSteps(
  steps: readonly GuidedStep[],
): readonly { key: Provided }[] {
  for (const step of steps)
    if (!(PROVIDED as readonly string[]).includes(step.key))
      throw new Error(`guided_step_unprovided:${step.key}`);
  return steps as readonly { key: Provided }[];
}

export const GUIDED_STEPS = guidedSteps(PROVIDED.map((key) => ({ key })));

/**
 * The existing control each step brings forward, first match wins; the step
 * adds no gate. Without a map the drawing tools are absent and the area step
 * opens and focuses their disclosure.
 */
const GUIDED_TARGET: Record<Provided, readonly string[]> = {
  place: ['[data-picker="place"] input'],
  area: ['.drawing-disclosure [data-tool]', '.drawing-disclosure > summary'],
  activity: ['[data-picker="activity"] input'],
  layers: ['.layer-chooser select'],
  answer: ['[data-action="story-next"]'],
};

/**
 * Reveals the step's control (opening any closed disclosure around it),
 * scrolls it into view and focuses it; the layer chooser also opens its
 * list. A disabled answer action stays disabled, as it is today.
 */
export function showGuidedStep(root: ParentNode, key: Provided): void {
  const control = GUIDED_TARGET[key]
    .map((selector) => root.querySelector<HTMLElement>(selector))
    .find((found) => found !== null);
  if (!control) return;
  for (
    let around = control.parentElement?.closest('details');
    around;
    around = around.parentElement?.closest('details')
  )
    around.open = true;
  control.scrollIntoView?.({ block: 'nearest' });
  control.focus();
  if (control instanceof HTMLSelectElement) openList(control);
}

/** showPicker needs a fresh user gesture; without one the focus stands. */
function openList(select: HTMLSelectElement): void {
  try {
    select.showPicker?.();
  } catch (error) {
    if (!(error instanceof DOMException && error.name === 'NotAllowedError'))
      throw error;
  }
}

export function GuidedStory({
  language,
  step,
  onStep,
}: {
  language: Language;
  step: number;
  onStep: (step: number) => void;
}) {
  const current = GUIDED_STEPS[step]!;
  return (
    <nav
      className="guided-story"
      data-part="guided"
      data-guided-step={current.key}
      aria-label={text(language, 'guided.label')}
    >
      <p className="guided-title">{text(language, 'opening.guided')}</p>
      <ol role="list">
        {GUIDED_STEPS.map((item, index) => (
          <li
            key={item.key}
            data-step={item.key}
            aria-current={index === step ? 'step' : undefined}
          >
            {text(language, `guided.step.${item.key}`)}
          </li>
        ))}
      </ol>
      <div className="guided-moves">
        {step > 0 ? (
          <button type="button" onClick={() => onStep(step - 1)}>
            {text(language, 'guided.back')}
          </button>
        ) : null}
        {step < GUIDED_STEPS.length - 1 ? (
          <button type="button" onClick={() => onStep(step + 1)}>
            {text(language, 'guided.next')}
          </button>
        ) : null}
      </div>
    </nav>
  );
}
