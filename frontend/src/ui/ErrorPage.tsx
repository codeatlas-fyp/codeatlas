import type { ReactNode } from "react";
import { Link } from "react-router";
import { ApiError, errorMessage } from "../api/client";

/**
 * Plain titles for the error codes a page can end on. The first three are the classic
 * error page's titles (templates/error.html); the API sends no title (gap for Areej).
 */
const TITLES: Record<string, string> = {
  case_not_found: "No such case",
  requirement_not_in_case: "That requirement is not part of this case",
  bundle_corrupt: "This bundle failed its integrity check",
  network_error: "CodeAtlas could not be reached",
};

export function errorTitle(error: unknown): string {
  const code = error instanceof ApiError ? error.code : null;
  return (code && TITLES[code]) || "Something went wrong";
}

export interface ErrorPageProps {
  error: unknown;
  /** Ways back. Defaults to Overview and All cases. */
  actions?: ReactNode;
}

/** A page-level error: plain title, the API's code and message as sent, and a way back. */
export function ErrorPage({ error, actions }: ErrorPageProps) {
  const api = error instanceof ApiError ? error : null;
  const network = api?.code === "network_error";
  return <section className="empty errorpage" role="alert" aria-labelledby="error-h">
    <div className="eyebrow">{[api?.status, api?.code].filter(Boolean).join(" · ") || "Error"}</div>
    <h1 id="error-h">{errorTitle(error)}</h1>
    <p className="sub">{errorMessage(error)}</p>
    <div className="row">
      {network && <button type="button" className="btn" onClick={() => window.location.reload()}>Try again</button>}
      {actions ?? <><Link className={network ? "btn ghost" : "btn"} to="/overview">Back to Overview</Link><Link className="btn ghost" to="/cases">All cases</Link></>}
    </div>
  </section>;
}
