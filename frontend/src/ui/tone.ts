/**
 * Tones are the colour tokens in tokens.css (--pass, --fail, --review, --unknown)
 * plus a neutral `muted`. They are presentation only.
 *
 * `toneOf` lower-cases a value from the API and uses it as a tone when a token of
 * that name exists, otherwise `muted`. It never decides what a verdict means; the
 * text shown is always the API value.
 */
export const TONES = ["pass", "fail", "review", "unknown", "muted"] as const;
export type Tone = (typeof TONES)[number];

export function toneOf(value: string | null | undefined): Tone {
  const lower = (value ?? "").toLowerCase();
  return (TONES as readonly string[]).includes(lower) ? (lower as Tone) : "muted";
}
