import type { Check } from "./types";

// Moved unchanged from src/main.tsx.
// Known gap: this component matches the rule id, outcome, "PROVISIONAL:" prefix and
// ruleset label in React. It predates the no-domain-data rule and is kept because it
// already works; it should read these facts from G1/G3 (PR A1) in F3/F4.
export function SemanticProvenance({ checks, rulesetVersion }: { checks: Check[]; rulesetVersion: string }) {
  const c9 = checks.find((check) => check.case === "C9");
  const labelled = /(^|,)C9@4(,|$)/.test(rulesetVersion);
  const provisional = Boolean(labelled && c9 && c9.outcome === "SATISFIED" && c9.message.startsWith("PROVISIONAL:"));
  return <div role="note" aria-label="Semantic provenance" className={provisional ? "notice semantic-provenance provisional" : "notice semantic-provenance"}>
    <p><strong>Semantic links are unverified suggestions, not confirmed traceability.</strong> They can satisfy the advisory C9 check, so they can contribute to this verdict, including PASS.</p>
    {c9 ? <p>C9 (advisory): {c9.outcome}{provisional ? " · PROVISIONAL: rests on an unverified semantic suggestion" : ""}. {c9.message}</p> : <p>C9 (advisory): no result recorded.</p>}
    {c9 && !labelled && <p>This verdict used an earlier C9 version, which does not mark results that rest on unverified suggestions as PROVISIONAL.</p>}
  </div>;
}
