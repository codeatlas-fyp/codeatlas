import type { CSSProperties } from "react";

export interface StepperStage {
  /** Stage id from the API (GET /api/evaluation-stages once PR A1 lands). */
  id: string;
  /** Label from the API, shown as is. */
  label: string;
  /** Optional API message for the list variant. */
  detail?: string;
  /** Optional time already formatted for display. */
  time?: string;
}

export type StepState = "done" | "now" | "failed" | "pending";

export interface StepperProps {
  /** Accessible name of the list. */
  label: string;
  /** Stages in API order. React never reorders or invents them. */
  stages: StepperStage[];
  /** Id of the stage in progress. */
  current?: string | null;
  /** Id of the stage that failed. Takes precedence over `current`. */
  failed?: string | null;
  /** Every stage finished. */
  complete?: boolean;
  variant?: "bar" | "list";
}

const STATE_TEXT: Record<StepState, string> = {
  done: "finished",
  now: "in progress",
  failed: "failed",
  pending: "not started",
};

export function stepStates(stages: StepperStage[], current?: string | null, failed?: string | null, complete = false): StepState[] {
  const failedAt = failed ? stages.findIndex((stage) => stage.id === failed) : -1;
  const currentAt = current ? stages.findIndex((stage) => stage.id === current) : -1;
  return stages.map((_, index) => {
    if (failedAt >= 0) return index < failedAt ? "done" : index === failedAt ? "failed" : "pending";
    if (complete) return "done";
    if (currentAt >= 0) return index < currentAt ? "done" : index === currentAt ? "now" : "pending";
    return "pending";
  });
}

/**
 * Stage progress. Each step names its state in text (visually hidden in the bar
 * variant), so colour is never the only signal. The list is a polite live region.
 */
export function Stepper({ label, stages, current, failed, complete = false, variant = "bar" }: StepperProps) {
  const states = stepStates(stages, current, failed, complete);
  if (variant === "list") {
    return <ol className="vsteps" aria-label={label} aria-live="polite">
      {stages.map((stage, index) => {
        const state = states[index];
        const mark = state === "done" ? "✓" : state === "failed" ? "✕" : String(index + 1);
        return <li key={stage.id} className={state === "pending" ? undefined : state} aria-current={state === "now" ? "step" : undefined}>
          <span className={state === "pending" ? "dot" : `dot ${state}`} aria-hidden="true">{mark}</span>
          <span>{stage.label}<span className="sr-only">, {STATE_TEXT[state]}</span></span>
          <span className="meta">{stage.detail ?? ""}</span>
          <span className="mono meta">{stage.time ?? ""}</span>
        </li>;
      })}
    </ol>;
  }
  const style = { "--steps": Math.max(stages.length, 1) } as CSSProperties;
  return <ol className="stepper" aria-label={label} aria-live="polite" style={style}>
    {stages.map((stage, index) => {
      const state = states[index];
      return <li key={stage.id} className={state === "pending" ? undefined : state} aria-current={state === "now" ? "step" : undefined}>
        {stage.label}<span className="sr-only">, {STATE_TEXT[state]}</span>
      </li>;
    })}
  </ol>;
}
