import { useState } from "react";

/** Copies a value (for example a bundle hash) to the clipboard. Nothing is stored. */
export function CopyButton({ value, label }: { value: string; label: string }) {
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");
  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setState("copied");
    } catch {
      setState("failed");
    }
  }
  return <>
    <button type="button" className="btn ghost" style={{ minHeight: 30, padding: "3px 10px" }} aria-label={label} onClick={() => void copy()}>Copy</button>
    <span role="status" className="meta">{state === "copied" ? "Copied" : state === "failed" ? "Copy is not available in this browser" : ""}</span>
  </>;
}
