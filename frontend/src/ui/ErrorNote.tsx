import { ApiError, errorMessage } from "../api/client";

/**
 * Shows an error exactly as the API worded it, with its code when the API sent one.
 * React never rewrites the message.
 */
export function ErrorNote({ error }: { error: unknown }) {
  const code = error instanceof ApiError ? error.code : null;
  return <div className="errornote" role="alert">
    {code && <span className="tag mono">{code}</span>}
    <span>{errorMessage(error)}</span>
  </div>;
}
