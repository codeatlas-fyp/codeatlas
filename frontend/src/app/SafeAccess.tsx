/** The shared read-only access statement (same wording as the classic pages' footer). */
export const SAFE_ACCESS_TEXT = "CodeAtlas reads Jira and GitHub with read-only access. It never edits your tickets, code or pull requests.";

export function SafeAccess() {
  return <div className="foot">
    <strong><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" aria-hidden="true"><rect x="5" y="11" width="14" height="10" rx="2" /><path d="M8 11V7a4 4 0 0 1 8 0v4" /></svg>Safe access</strong>
    <span>{SAFE_ACCESS_TEXT}</span>
  </div>;
}
