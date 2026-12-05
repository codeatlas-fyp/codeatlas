import { Link } from "react-router";

/** The globe-and-trace logo from the mock-up. */
export function LogoMark() {
  return <svg aria-hidden="true" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 96 96"><rect width="96" height="96" rx="24" fill="#3B7EA1" /><g fill="none" stroke="#FFFFFF" strokeOpacity=".32" strokeWidth="2.5"><circle cx="48" cy="48" r="30" /><ellipse cx="48" cy="48" rx="13" ry="30" /><path d="M18 48h60" /></g><path d="M30 62 C 38 62, 40 34, 48 40 S 58 58, 66 32" fill="none" stroke="#FFFFFF" strokeWidth="4.5" strokeLinecap="round" /><g fill="#3B7EA1" stroke="#FFFFFF" strokeWidth="4"><circle cx="30" cy="62" r="6" /><circle cx="48" cy="40" r="6" /><circle cx="66" cy="32" r="6" /></g></svg>;
}

export function Logo() {
  return <Link className="logo" to="/overview" aria-label="CodeAtlas home"><LogoMark />CodeAtlas</Link>;
}
