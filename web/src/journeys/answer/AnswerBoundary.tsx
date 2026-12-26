/**
 * One failing answer fails alone. What a part or the choice of districts
 * throws while it is drawn stops here: the page keeps its line, its Back and
 * its next questions. Nothing of the error is read, shown, kept or logged.
 */
import { Component, type ReactNode } from 'react';

type Props = {
  children: ReactNode;
  /** What stands in the place of the answer that could not be drawn. */
  fallback: ReactNode;
  /** Tells the page once, so that the turn lets its subject and source go. */
  onFail: () => void;
};

export class AnswerBoundary extends Component<Props, { failed: boolean }> {
  override state = { failed: false };

  static getDerivedStateFromError(): { failed: boolean } {
    return { failed: true };
  }

  override componentDidCatch(): void {
    this.props.onFail();
  }

  override render(): ReactNode {
    return this.state.failed ? this.props.fallback : this.props.children;
  }
}
