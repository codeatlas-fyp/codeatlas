import { Link } from "react-router";
import { EmptyState } from "../ui/EmptyState";

/** Unknown /app/... path. Wording from the approved mock-up (see the wording gaps list). */
export function NotFound() {
  return <EmptyState
    className="notfound"
    headingLevel={1}
    eyebrow="404"
    title="Page not found"
    actions={<><Link className="btn" to="/overview">Back to Overview</Link><Link className="btn ghost" to="/cases">All cases</Link></>}
  >This link does not match any page or stored case.</EmptyState>;
}
