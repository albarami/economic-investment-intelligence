import { text } from '../i18n';
import type { AnswerPartProps } from '../journeys/answer/contract';

export function LayerAnswer({ asked, language }: AnswerPartProps) {
  return (
    <p className="atlas-map-guide">
      {text(language, `atlas.guide.${asked.key}` as Parameters<typeof text>[1])}
    </p>
  );
}
