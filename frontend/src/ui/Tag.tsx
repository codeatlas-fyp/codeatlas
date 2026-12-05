import type { ReactNode } from "react";
import type { Tone } from "./tone";

export type TagTone = Tone | "info" | "sage";

export interface TagProps {
  children: ReactNode;
  /** Colour only; the children carry the meaning. `muted` is the plain grey tag. */
  tone?: TagTone;
}

export function Tag({ children, tone = "muted" }: TagProps) {
  return <span className={tone === "muted" ? "tag" : `tag ${tone}`}>{children}</span>;
}
