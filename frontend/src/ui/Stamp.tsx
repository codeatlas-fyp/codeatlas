import { toneOf, type Tone } from "./tone";

export interface StampProps {
  /** The text to show, exactly as the API sends it. A stamp always has text. */
  label: string;
  /** Colour. Defaults to the tone named by the label, else muted. */
  tone?: Tone;
  size?: "sm" | "md" | "lg";
}

/** Verdict-style stamp: text, a dot and colour together. Never colour alone. */
export function Stamp({ label, tone, size = "md" }: StampProps) {
  const resolved = tone ?? toneOf(label);
  const sizeClass = size === "md" ? "" : ` stamp--${size}`;
  return <span className={`stamp stamp--${resolved}${sizeClass}`} data-tone={resolved}>{label}</span>;
}
